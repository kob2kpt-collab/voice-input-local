"""Check ALAC conversion with real M4A packets, including an empty final element."""

import logging
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import av

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

with patch("voice_input_app.logger.get_logger", return_value=logging.getLogger(__name__)):
    from voice_input_app.audio_files import convert_media_to_wav_16k_mono


ALAC_FRAME_SAMPLES = 4096
EMPTY_PACKET = bytes.fromhex("00001200000001c0")
PACKET_WITHOUT_END_TAG = bytes.fromhex("0000120000000000")


def write_alac(path, *payloads):
    with av.open(str(path), mode="w", format="ipod") as output:
        stream = output.add_stream("alac", rate=48000)
        stream.codec_context.layout = "mono"
        for index, payload in enumerate(payloads):
            pts = index * ALAC_FRAME_SAMPLES
            if payload is None:
                frame = av.AudioFrame(format="s16p", layout="mono", samples=ALAC_FRAME_SAMPLES)
                frame.sample_rate = 48000
                frame.pts = pts
                frame.planes[0].update(bytes(frame.planes[0].buffer_size))
                for packet in stream.encode(frame):
                    output.mux(packet)
            else:
                packet = av.Packet(payload)
                packet.stream = stream
                packet.pts = packet.dts = pts
                packet.duration = ALAC_FRAME_SAMPLES
                output.mux(packet)
        for packet in stream.encode(None):
            output.mux(packet)


class AlacConversionTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        temp_root = patch.object(tempfile, "tempdir", directory.name)
        temp_root.start()
        self.addCleanup(temp_root.stop)

    def test_empty_final_packet_preserves_preceding_audio(self):
        control = self.root / "normal.m4a"
        source = self.root / "empty_tail.m4a"
        write_alac(control, None, None)
        write_alac(source, None, None, EMPTY_PACKET)

        expected, expected_duration = convert_media_to_wav_16k_mono(control)
        actual, duration = convert_media_to_wav_16k_mono(source)

        self.assertEqual(actual.read_bytes(), expected.read_bytes())
        self.assertEqual(duration, expected_duration)

    def test_empty_packet_before_end_remains_an_error(self):
        source = self.root / "empty_middle.m4a"
        write_alac(source, None, EMPTY_PACKET, None)
        with self.assertRaises(av.error.InvalidDataError):
            convert_media_to_wav_16k_mono(source)

    def test_malformed_final_packet_remains_an_error(self):
        source = self.root / "broken_tail.m4a"
        write_alac(source, None, PACKET_WITHOUT_END_TAG)
        with self.assertRaises(av.error.InvalidDataError):
            convert_media_to_wav_16k_mono(source)


if __name__ == "__main__":
    unittest.main()
