import asyncio
import subprocess
from pathlib import Path

FOLDER = Path(__file__).parent.parent / "frontend" / "src" / "voice"
# Silence at both ends would sound like waiting.
SILENCE = "silenceremove=start_periods=1:start_threshold=-45dB"
TRIM = f"{SILENCE},areverse,{SILENCE},areverse"


async def record(text: str, name: str, gate: asyncio.Semaphore) -> None:
    """Save one fixed sentence in Genie's voice. Needs ffmpeg."""
    from backend.agent.voice import speak

    async with gate:
        sound = b"".join([part async for part in speak(text)])
    raw = ["-f", "s16le", "-ar", "24000", "-ac", "1", "-i", "pipe:"]
    target = [*raw, "-af", TRIM, "-b:a", "48k", str(FOLDER / f"{name}.mp3")]
    command = ["ffmpeg", "-y", "-loglevel", "error", *target]
    await asyncio.to_thread(subprocess.run, command, input=sound, check=True)


async def record_missing() -> None:
    from backend.agent.phrases import list_clips

    gate = asyncio.Semaphore(6)
    missing = {
        text: name for text, name in list_clips().items() if not (FOLDER / f"{name}.mp3").exists()
    }
    await asyncio.gather(*(record(text, name, gate) for text, name in missing.items()))
    print(f"Recorded {len(missing)} sentences")


if __name__ == "__main__":
    asyncio.run(record_missing())
