
import subprocess
from pathlib import Path


# Get the project root directory
BASE_DIR = Path(__file__).resolve().parent.parent

# Define the audio storage directory
AUDIO_DIR = BASE_DIR / "audio"

# Create the directory if it does not exist
AUDIO_DIR.mkdir(parents=True, exist_ok=True)


def extract_audio(video_path, file_id):

    # Define the output audio file
    audio_path = AUDIO_DIR / f"{file_id}.wav"

    # FFmpeg command to extract audio
    command = [
        "ffmpeg",
        "-y",
        "-i", str(video_path),
        "-vn",
        "-acodec", "pcm_s16le",
        "-ar", "16000",
        "-ac", "1",
        str(audio_path)
    ]

    print("Extracting audio from interview...")

    try:

        # Execute the FFmpeg command
        subprocess.run(
            command,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace"
        )

        print(f"Audio extracted successfully: {audio_path}")

        return audio_path

    except FileNotFoundError:

        raise RuntimeError("FFmpeg is not installed or not in PATH.")

    except subprocess.CalledProcessError as error:

        audio_path.unlink(missing_ok=True)

        raise RuntimeError(
            f"Audio extraction failed: {error.stderr}"
        )
