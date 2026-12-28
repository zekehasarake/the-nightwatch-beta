"""Reads a text aloud into a sound file, in English, on this PC (the add-on "Read aloud": sherpa-onnx with the Kokoro voices).
usage: speak.py TEXT_FILE OUT.wav [VOICE]   voices: bella, nicole, sarah, sky, adam, michael (American), emma, isabella, george, lewis (British)"""
import glob
import os
import re
import sys
import wave

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import document
import extras
import guard

VOICES = ["", "bella", "nicole", "sarah", "sky", "adam", "michael", "emma", "isabella", "george", "lewis"]  # in the order of the voice file
RATE = 24000


def model():
    """The folder of the voices, or None."""
    return next((os.path.dirname(x) for x in glob.glob(os.path.join(extras.PROGRAMS, "voices", "*", "voices.bin"))), None)


def ready():
    return bool(model()) and os.path.isdir(os.path.join(extras.PACKAGES, "sherpa_onnx")) or bool(model()) and any(os.path.isdir(os.path.join(x, "sherpa_onnx")) for x in sys.path)


def pieces(text, most=350):
    """Whole sentences, a few at a time: long ones would be cut off by the voice. A line without a full stop, such as a heading, ends there."""
    r = []
    for line in text.splitlines():
        now = ""
        for s in re.split(r"(?<=[.!?;:])\s+", re.sub(r"[*_#`|]+", " ", line).strip()):
            while len(s) > most:
                at = s.rfind(" ", 1, most)
                at = at if at > 0 else most
                r += [x for x in (now, s[:at]) if x]
                now, s = "", s[at:].strip()
            if now and len(now) + len(s) >= most:
                r.append(now)
                now = ""
            now = (now + " " + s).strip()
        if re.search(r"\w", now):
            r.append(now)
    return r


def voice():
    import sherpa_onnx as s
    m = model()
    at = lambda x: os.path.join(m, x)
    k = s.OfflineTtsKokoroModelConfig(model=at("model.onnx"), voices=at("voices.bin"), tokens=at("tokens.txt"), data_dir=at("espeak-ng-data"))
    return s.OfflineTts(s.OfflineTtsConfig(model=s.OfflineTtsModelConfig(kokoro=k, num_threads=max(1, min(6, (os.cpu_count() or 2) // 2))), max_num_sentences=1))


def write(parts, out, say):
    """say(piece) gives the sound of one piece. The file appears only when it is whole; a piece without sound is an error, never a silent gap."""
    seconds = 0
    try:
        with wave.open(out + ".part", "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            for p in parts:
                sound = say(p)
                if len(sound) < RATE // 20:
                    raise ValueError("This could not be spoken: " + p[:100])
                w.writeframes(b"".join(int(max(-1, min(1, x)) * 32767).to_bytes(2, "little", signed=True) for x in sound) + bytes(RATE // 2))
                seconds += len(sound) / RATE + 0.25
        os.replace(out + ".part", out)
    finally:
        if os.path.exists(out + ".part"):
            os.remove(out + ".part")
    return seconds


def speak(source, out, name="bella"):
    s = guard.settings()
    source, out = (os.path.join(s["project"], x) for x in (source, out))
    if name not in VOICES[1:]:
        raise ValueError("Voices: " + ", ".join(VOICES[1:]))
    if not guard.readable(source, s) or not guard.writable(out, s):
        raise ValueError("You may read and save only where your other tools may.")
    if not out.lower().endswith(".wav"):
        raise ValueError("The sound file must end in .wav")
    if not ready():
        raise ValueError('The add-on "Read aloud" is not installed. The user can add it at the bottom of the page.')
    with open(source, "rb") as f:
        parts = pieces(document.text(os.path.basename(source), f.read()))
    if not parts:
        raise ValueError("There are no words in it.")
    v = voice()
    print("Saved %s: %d seconds of speech" % (out, write(parts, out, lambda p: v.generate(p, sid=VOICES.index(name), speed=1.0).samples)))


def page():
    """For the page: words from stdin, a sound file to stdout. No files of the user are touched."""
    import tempfile
    parts = pieces(sys.stdin.buffer.read().decode("utf-8", "replace")[:4000])
    with tempfile.TemporaryDirectory() as d:
        v = voice()
        write(parts or ["Nothing to say."], os.path.join(d, "a.wav"), lambda p: v.generate(p, sid=1, speed=1.0).samples)
        with open(os.path.join(d, "a.wav"), "rb") as f:
            sys.stdout.buffer.write(f.read())


def instructions():
    return ("- Read aloud, English only: python \"%s\" TEXT_FILE OUT.wav [VOICE] speaks a text, Word or PDF file into a sound file. Voices: %s. A minute of speech takes about half a minute to make. "
            "Write out what should not be read as it stands, such as tables and web addresses.") % (os.path.abspath(__file__), ", ".join(VOICES[1:]))


def check():
    import tempfile
    assert pieces("# Title\nOne. Two!\n\n---\n| a | b |") == ["Title", "One. Two!", "a   b"], pieces("# Title\nOne. Two!\n\n---\n| a | b |")
    long = pieces("word " * 300 + "end. " + "x" * 800)
    assert max(map(len, long)) <= 350 and "".join(long).replace(" ", "") == "word" * 300 + "end." + "x" * 800
    assert pieces("It costs $128.50 at 10:45.") == ["It costs $128.50 at 10:45."]
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "a.wav")
        assert 1.2 < write(["a"], out, lambda p: [0.5, -2.0] * (RATE // 2)) < 1.3
        with wave.open(out) as w:
            assert w.getframerate() == RATE and w.readframes(2) == b"\xff\x3f\x01\x80"
        os.remove(out)
        try:
            write(["a", "b"], out, lambda p: [0.1] * RATE if p == "a" else [])
            raise AssertionError("a gap")
        except ValueError:
            assert not os.listdir(d)
    print("speak.py OK")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:] == ["--check"]:
        check()
    elif sys.argv[1:] == ["--page"]:
        extras.on_path()
        page()
    elif len(sys.argv) in (3, 4):
        extras.on_path()
        try:
            speak(*sys.argv[1:])
        except (ValueError, OSError) as e:
            sys.exit(str(e))
    else:
        sys.exit(__doc__)
