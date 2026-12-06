"""Float, double and headerless-PCM audio reach the component as int16 (#10)."""

import struct

import numpy as np
import pytest

from oui.multi_time_vis import jsobj_of_audio, pcm_to_jsobj
from oui.multi_time_vis.pcm import INT16_MAX, pcm_to_wf, to_int16


@pytest.mark.parametrize("dtype", ["float32", "float64"])
def test_floats_are_scaled_to_full_scale_and_clipped(dtype):
    wf = np.array([0.0, 0.5, 1.0, -1.0, 1.5, -2.0], dtype=dtype)
    out = to_int16(wf)
    assert out.dtype == np.int16
    assert out.tolist() == [0, 16384, INT16_MAX, -INT16_MAX, INT16_MAX, -INT16_MAX]  # clipped, never wrapped


def test_nan_becomes_silence_and_a_custom_full_scale_is_honoured():
    assert to_int16(np.array([np.nan, 0.5])).tolist() == [0, 16384]
    assert to_int16([2.0, -2.0], float_full_scale=2.0).tolist() == [INT16_MAX, -INT16_MAX]


def test_integer_widths_are_rescaled_to_16_bits():
    assert to_int16(np.array([128, 255, 0], dtype="uint8")).tolist() == [0, 127 * 256, -128 * 256]  # unsigned, centred
    assert to_int16(np.array([1, -1], dtype="int8")).tolist() == [256, -256]
    assert to_int16(np.array([1, -1], dtype="int16")).tolist() == [1, -1]
    assert to_int16(np.array([1 << 16, -(1 << 16), (1 << 31) - 1], dtype="int32")).tolist() == [1, -1, 32767]
    assert to_int16([1, -1, 32767]).tolist() == [1, -1, 32767]  # a list of ints is taken as int16 values
    with pytest.raises(ValueError, match="outside the int16 range"):
        to_int16(np.array([0x123456, -0x123456], dtype="int64"))  # 24-bit samples in an int64 are not silently squared off


def test_a_frames_by_channels_array_is_averaged_to_mono_and_deeper_arrays_are_refused():
    stereo = np.array([[0.5, 0.0], [1.0, -1.0]])
    assert to_int16(stereo).tolist() == [8192, 0]
    with pytest.raises(ValueError, match="1-D waveform"):
        to_int16(np.zeros((2, 2, 2)))


def test_infinities_clip_without_a_warning():
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert to_int16(np.array([np.inf, -np.inf])).tolist() == [INT16_MAX, -INT16_MAX]


@pytest.mark.parametrize("order,fmt", [("little", "<"), ("big", ">")])
def test_pcm_int16_byte_order(order, fmt):
    data = struct.pack(f"{fmt}4h", 0, 1000, -1000, 32767)
    wf, sr = pcm_to_wf(data, sample_rate=16000, sample_width=2, byte_order=order)
    assert wf.tolist() == [0, 1000, -1000, 32767] and sr == 16000


def test_pcm_24_bit_is_decoded_with_its_sign():
    for order in ("little", "big"):
        samples = [0x123456, -0x123456, -1]
        raw = b"".join((v & 0xFFFFFF).to_bytes(3, order) for v in samples)
        wf, _ = pcm_to_wf(raw, sample_rate=8000, sample_width=3, byte_order=order)
        assert wf.tolist() == [0x1234, -0x1235, -1]  # arithmetic shift: floor, so -0x123456 >> 8 == -0x1235


def test_pcm_8_bit_is_unsigned_and_32_bit_int_is_shifted():
    wf, _ = pcm_to_wf(bytes([128, 255, 0]), sample_rate=8000, sample_width=1)
    assert wf.tolist() == [0, 127 * 256, -128 * 256]
    wf, _ = pcm_to_wf(struct.pack("<2i", 1 << 16, -(1 << 16)), sample_rate=8000, sample_width=4)
    assert wf.tolist() == [1, -1]


@pytest.mark.parametrize("width,code", [(4, "f"), (8, "d")])
def test_pcm_float_samples(width, code):
    wf, _ = pcm_to_wf(struct.pack(f"<3{code}", 0.0, 0.5, -3.0), sample_rate=8000, sample_width=width, sample_format="float")
    assert wf.tolist() == [0, 16384, -INT16_MAX]


def test_multichannel_pcm_is_averaged_to_mono():
    data = struct.pack("<6h", 100, 300, -50, 50, 7, 8)  # three stereo frames
    wf, _ = pcm_to_wf(data, sample_rate=8000, sample_width=2, channels=2)
    assert wf.tolist() == [200, 0, 8]  # 7.5 rounds to the even 8


@pytest.mark.parametrize("kwargs,match", [
    (dict(sample_width=5), "int samples are"),
    (dict(sample_width=2, sample_format="float"), "float samples are"),
    (dict(sample_width=2, sample_format="complex"), "sample_format"),
    (dict(sample_width=2, byte_order="middle"), "byte_order"),
    (dict(sample_width=2, sample_rate=0), "positive"),
    (dict(sample_width=2, channels=3), "whole number"),
])
def test_pcm_refusals_name_the_problem(kwargs, match):
    args = dict(sample_rate=8000, sample_width=2, channels=1) | kwargs
    with pytest.raises(ValueError, match=match):
        pcm_to_wf(b"\x00\x00\x00\x00", **args)


def test_the_component_receives_int_lists_for_floats_and_pcm():
    wf = np.array([0.0, 0.5, -0.5], dtype="float32")
    jsobj = jsobj_of_audio((wf, 8000))
    channel = jsobj._trace["channel"]
    assert channel["wf"] == [0, 16384, -16384] and all(type(x) is int for x in channel["wf"])
    assert channel["sr"] == 8000

    pcm = pcm_to_jsobj(struct.pack("<3h", 0, 5, -5), sample_rate=8000, sample_width=2, title="raw")
    assert pcm._trace["channel"]["wf"] == [0, 5, -5] and pcm._trace["props"]["title"] == "raw"
    assert pcm._trace["channel"]["tt"] == int(3 / 8000 * 1_000_000)


def test_int16_input_is_unchanged():
    wf = np.array([1, -2, 3], dtype="int16")
    assert jsobj_of_audio((wf, 8000))._trace["channel"]["wf"] == [1, -2, 3]
    assert jsobj_of_audio(([1, -2, 3], 8000))._trace["channel"]["wf"] == [1, -2, 3]


def test_integer_data_still_passes_through_unchanged():
    """Regression: only floats are converted on the plain waveform path; ints are the component's own values."""
    import array

    for wf in (np.array([1000, -1000], dtype="int32"), np.array([1000, -1000]), (1000, -1000),
               array.array("i", [1000, -1000]), range(3)):
        channel = jsobj_of_audio((wf, 8000))._trace["channel"]
        assert channel["wf"] == list(wf) and all(type(x) is int for x in channel["wf"])


def test_a_list_with_any_float_is_converted_and_a_stereo_float_array_reaches_the_component():
    assert jsobj_of_audio(([1, 0.5], 8000))._trace["channel"]["wf"] == [32767, 16384]
    stereo = np.array([[0.5, 0.0], [1.0, -1.0]], dtype="float32")
    assert jsobj_of_audio((stereo, 8000))._trace["channel"]["wf"] == [8192, 0]
