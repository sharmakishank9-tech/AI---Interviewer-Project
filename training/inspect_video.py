"""Extract source video frames for visual review without changing recordings."""
import struct
import zlib
import argparse
from pathlib import Path
import av
import numpy as np


def png(path, array):
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    height, width, _ = array.shape
    path.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
                     + chunk(b'IDAT', zlib.compress(b''.join(b'\x00' + row.tobytes() for row in array))) + chunk(b'IEND', b''))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--video-index', type=int, choices=[0, 1])
    parser.add_argument('--seconds', type=int, nargs='+')
    parser.add_argument('--document-only', action='store_true')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    times = [[15, 60, 120, 180, 240, 300], [15, 180, 480, 900, 1500, 1950]]
    for index, path in enumerate(sorted((root / 'uploads').glob('*.mp4'))):
        if index >= len(times):
            break
        if args.video_index is not None and index != args.video_index:
            continue
        chosen = args.seconds or times[index]
        frames = []
        with av.open(str(path)) as container:
            for seconds in chosen:
                container.seek(seconds * 1000000)
                for frame in container.decode(video=0):
                    if frame.time >= seconds:
                        break
                full = frame.reformat(format='rgb24').to_ndarray()
                if args.document_only:
                    full = full[:, full.shape[1] // 2:]
                png(root / 'training/data' / f'video-{index}-{seconds}.png', full)
                frames.append(frame.reformat(width=640, height=360, format='rgb24').to_ndarray())
                print(path.stem, seconds, frame.time)
        if len(frames) % 2:
            frames.append(np.zeros_like(frames[-1]))
        sheet = np.concatenate([np.concatenate(frames[i:i+2], axis=1) for i in range(0, len(frames), 2)], axis=0)
        png(root / 'training/data' / f'video-inspection-{index}.png', sheet)
