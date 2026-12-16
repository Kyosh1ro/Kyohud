"""Diagnostic PAYDAY 2 limité à mods/kyodev/. Lecture locale uniquement."""
import argparse
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
import os
from pathlib import Path
import re
import sys


ENTRY = re.compile(r"^(\d\d:\d\d:\d\d) (\w+):\s*(.*)")
START = re.compile(r"^\(signatures\.cpp:\d+\) Scanning for signatures in PAYDAY2\.exe", re.I)
LEVEL = re.compile(r"^\[(ERROR|FATAL|WARN(?:ING)?)\]\s*", re.I)
FAILURE = re.compile(r"\b(?:failed|error|exception|attempt to|stack traceback)\b|\.lua:\d+:|Keeping native Tab:", re.I)

STATE = re.compile(r"^\(InitiateState\.cpp:\d+\) Initiating Hook", re.I)
MOD_PATH = re.compile(r"(?<![\w.-])mods[/\\]+([^/\\]+)(?=[/\\]|$)", re.I)


def mod_source(text):
    """An explicit path outranks the public name. Never merge mixed sources."""
    folders = MOD_PATH.findall(text)
    if not folders:
        return None
    return all(folder.casefold() == "kyodev" for folder in folders)


def scoped_entries(stream):
    # TeamTabTrace can precede localization. Resolve pathless tags at the end
    # of each Lua state, never from a previous scene or a different launch.
    pending = []
    origins = set()
    for number, line in enumerate(stream, 1):
        entry = ENTRY.match(line)
        if not entry:
            if pending and mod_source(line) and re.search(r"\.lua:\d+", line):
                frames = pending[-1][-1]
                if len(frames) < 10:
                    frames.append(clean(line))
            continue
        time, channel, message = entry.groups()
        if channel == "Log" and (START.match(message) or STATE.match(message)):
            yield pending, origins == {True}
            pending = []
            origins = set()
        if message.startswith("[KyoHUD][Loc]") and mod_source(message) is not None:
            origins.add(mod_source(message))
        pending.append((number, time, channel, message, []))
    yield pending, origins == {True}


def clean(text):
    if re.search(r"token|password|authorization|cookie|secret|api[_-]?key|bearer\s", text, re.I):
        return "[contenu sensible masqué]"
    text = re.sub(r"https?://\S+|\b(?:\d{1,3}\.){3}\d{1,3}\b|\d{15,}|\b[\da-f]{32,}\b", "<masqué>", text, flags=re.I)
    text = re.sub(r"[A-Z]:[\\/]Users[\\/][^\\/]+", "<profil>", text, flags=re.I)
    return " ".join(text.split())[:1024]


def default_logs():
    mods = Path(__file__).resolve().parents[1]
    if mods.name.lower() == "mods":
        return mods / "logs"
    game = Path(os.environ.get("PAYDAY2_DIR", "G:/SteamLibrary/steamapps/common/PAYDAY 2"))
    return game / "mods" / "logs"


def latest_log(directory):
    candidates = []
    for path in directory.glob("????_??_??_log.txt"):
        try:
            date = datetime.strptime(path.name, "%Y_%m_%d_log.txt")
        except ValueError:
            continue
        if path.is_file():
            candidates.append((date, path))
    if not candidates:
        raise FileNotFoundError(f"Aucun journal SuperBLT daté dans {directory}")
    return max(candidates)[1]


@dataclass
class Hits:
    first: int
    start: str
    last: int = 0
    end: str = ""
    count: int = 0
    frames: list = field(default_factory=list)

    def add(self, number, time):
        self.last, self.end = number, time
        self.count += 1

    def location(self):
        if self.count == 1:
            return f"L{self.first} {self.start}"
        return f"L{self.first}-{self.last} {self.start}-{self.end}"


PERF = re.compile(r"^\[KyoDebug\] PERF (BEGIN|SUMMARY|PHASE|SKIP) mods/kyodev/ id=(\d+) (.+)$")
PHASE = re.compile(
    r"phase=([a-z_]+) n=(\d+) valid=(\d+) avg_ms=([\d.]+|\?) max_ms=([\d.]+|\?) slow2=(\d+)"
    r"(?: slow5=(\d+) slow10=(\d+))?"  # 0.2.0 only recorded the first threshold.
)
MAX_PHASES = 48


def timing(data):
    row = PHASE.fullmatch(data)
    if not row:
        return "mesure incomplète"
    name, count, valid, avg, peak, slow, slow5, slow10 = row.groups()
    if count == "0":
        return f"{name} : aucun appel terminé"
    if valid == "0":
        return f"{name} : 0/{count}, horloge indisponible ou invalide"
    if peak == "0.000":
        return f"{name} : {valid}/{count}, résolution insuffisante"
    detail = f", ≥ 5 ms : {slow5}, ≥ 10 ms : {slow10}" if slow5 is not None else ""
    return f"{name} : {valid}/{count}, moyenne {avg} ms, pic {peak} ms, ≥ 2 ms : {slow}{detail}"


def profile_entry(profiles, pending, entry, number, time):
    kind, key, data = entry.groups()
    where = f"L{number} {time} #{key}"
    if kind == "BEGIN":
        item = [f"{where} {clean(data)} — sans bilan (en cours ou interrompue)"]
        pending[key] = item
        profiles.append(item)
    elif kind == "SKIP":
        profiles.append([f"{where} capture ignorée : {clean(data)}"])
    elif kind == "SUMMARY":
        item = pending.get(key)
        if item is None:
            item = [""]
            profiles.append(item)
            pending[key] = item
        item[0] = f"{where} {clean(data)}"
    elif key in pending:
        item = pending[key]
        if len(item) <= MAX_PHASES:  # First line is the summary, not a phase.
            item.append("    " + timing(clean(data)))
        elif len(item) == MAX_PHASES + 1:
            item.append("    Limite de phases atteinte : bilan tronqué.")


HUD_SETUP = "[INFO] [BLT] Setting up mod 'KyoHUD - Killfeed & Combat Score'"


def log_report(path, full_day):
    issues = {}
    markers = deque(maxlen=12)
    profiles = deque(maxlen=12)
    checks = deque(maxlen=12)
    start = end = None
    launches = 0
    with path.open(encoding="utf-8-sig", errors="replace") as stream:
        for entries, confirmed in scoped_entries(stream):
            pending = {}  # Capture IDs restart with each Lua state.
            setups = 0
            ready = captured = False
            loc = hud = None
            for number, time, channel, message, frames in entries:
                if channel == "Log" and START.match(message):
                    launches += 1
                    if not full_day:
                        issues.clear()
                        markers.clear()
                        profiles.clear()
                        checks.clear()
                        start = time
                start, end = start or time, time
                level = LEVEL.match(message)
                body = message[level.end():] if level else message
                source = mod_source(body)
                # Presence only: a conflicting name never qualifies pathless issues.
                if channel == "Lua" and not level:
                    if message == HUD_SETUP:
                        setups += 1
                    elif message.startswith("[KyoDebug] READY"):
                        ready = True
                    elif message.startswith("[KyoHUD][Loc] Loaded:"):
                        loc = f"L{number} {time}"
                    elif message == "[KyoHUD] HUD panel initialized.":
                        hud = f"L{number} {time}"
                if source is False:
                    continue
                if source and channel == "Lua" and not level:
                    entry = PERF.match(message)
                    if entry:
                        if entry[1] in ("BEGIN", "SUMMARY"):
                            captured = True
                        profile_entry(profiles, pending, entry, number, time)
                        continue
                if not level and message.startswith(("[KyoDebug] MARK ", "[KyoDebug] READY",
                                                     "[KyoDebug] PROFILER version=", "[KyoDebug] CHECK reason=")):
                    markers.append(f"L{number} {time} {clean(message)}")
                    continue
                if not (source or frames or (confirmed and body.startswith("[KyoHUD]"))):
                    continue
                if level:
                    severity = level[1].upper()
                    message = body
                elif channel.lower() in ("error", "fatal", "warn", "warning"):
                    severity = channel.upper()
                elif channel == "Lua" and FAILURE.search(message):
                    severity = "LUA?"
                elif message.startswith("[KyoHUD][TeamTabTrace]"):
                    markers.append(f"L{number} {time} {clean(message)}")
                    continue
                else:
                    continue
                severity = {"WARNING": "WARN", "FATAL": "ERROR"}.get(severity, severity)
                key = severity, message
                if key not in issues:
                    issues[key] = Hits(number, time, frames=frames)
                issues[key].add(number, time)

            notes = []
            if setups > 1 and (loc or hud):
                notes.append(f"{setups} déclarations KyoHUD dans le même état Lua")
            if loc and (setups or ready):
                status = "confirmée" if confirmed else "non confirmée"
                notes.append(f"localisation de kyodev {status}")
            if ready and hud and not captured:
                notes.append("HUD initialisé, aucune capture démarrée pour kyodev")
            if notes:
                checks.append(f"{hud or loc} | " + " ; ".join(notes))

    if not start:
        raise ValueError(f"{path.name} : aucune entrée horodatée lisible")
    scope = "journée complète" if full_day else "dernier lancement"
    if not launches:
        scope = "fichier entier, début de lancement inconnu"
    result = [f"SuperBLT | mods/kyodev/ | {path.name} | {scope} | {start} - {end}"]
    for severity in ("ERROR", "LUA?", "WARN"):
        for (kind, message), hits in issues.items():
            if kind == severity:
                result.append(f"[{kind}] x{hits.count} {hits.location()} | {clean(message)}")
                for frame in hits.frames:
                    result.append(f"    {frame}")
    if not issues and not checks:
        result.append("Aucun signal reconnu dans ce périmètre.")
    if checks:
        result.append("Contrôle de la cible | la localisation seule ne prouve pas l’origine du rendu :")
        result.extend(checks)
    if profiles:
        result.append("Profilage automatique | temps inclusifs os.clock, valides/appels | intervalles HUD, pas des FPS")
        for profile in profiles:
            result.extend(profile)
    if markers:
        result.append("Repères récents :")
        result.extend(markers)
    stamp = datetime.strptime(path.name[:10] + " " + start, "%Y_%m_%d %H:%M:%S")
    return result, stamp if launches or full_day else None


def crash_report(directory, start):
    for name in ("crash.txt", "crashlog.txt"):
        path = directory / name
        if not path.is_file():
            continue
        lines = []
        active = False
        with path.open(encoding="utf-8-sig", errors="replace") as stream:
            for line in stream:
                line = line.strip()
                if line.startswith("Application has crashed:"):
                    lines = []
                    active = True
                if line.startswith(("-----", "Callstack:", "System information")):
                    active = False
                if active and line and len(lines) < 15:
                    lines.append(line)
        if lines:
            # A caller from kyodev cannot turn a different mod's failure into ours.
            header = lines[:lines.index("SCRIPT STACK")] if "SCRIPT STACK" in lines else lines
            if any(mod_source(line) is False for line in header) or not any(mod_source(line) for line in lines):
                break
            stamp = datetime.fromtimestamp(path.stat().st_mtime).replace(microsecond=0)
            status = "fichier antérieur à la période" if start and stamp < start else "lien avec le lancement non établi"
            yield f"\nCrash séparé | {name} | {stamp} (modification) | {status}"
            yield from (clean(line) for line in lines if mod_source(line) is not False)
            return
    yield "Aucun crash lié à mods/kyodev/ identifié dans le dernier rapport."


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--logs", type=Path, default=default_logs(), help="Dossier mods/logs")
    parser.add_argument("--crash-dir", type=Path, default=Path(os.environ.get("LOCALAPPDATA", "")) / "PAYDAY 2")
    parser.add_argument("--full-day", action="store_true", help="Tous les lancements du dernier journal")
    args = parser.parse_args()
    start = None
    failed = False
    try:
        messages, start = log_report(latest_log(args.logs), args.full_day)
        print(*messages, sep="\n")
    except (OSError, ValueError) as exc:
        print(f"SuperBLT : {exc}", file=sys.stderr)
        failed = True
    try:
        for line in crash_report(args.crash_dir, start):
            print(line)
    except OSError as exc:
        parser.exit(1, f"Crash : {exc}\n")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
