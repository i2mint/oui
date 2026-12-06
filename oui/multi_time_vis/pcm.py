"""Convert non-int16 audio to the int16 samples the multi-time-vis component expects (#10).

The JS component takes ``wf`` as a list of 16-bit integers plus a sample rate. Two inputs it could not
take before are converted here, in Python, before they reach the JS:

- **float and double waveforms**, by convention in ``[-1.0, 1.0]`` (what ``soundfile`` and ``librosa``
  return by default): scaled by ``32767`` and clipped, so ``+1.0`` is full scale and nothing wraps;
- **headerless PCM** (raw bytes whose sample rate, sample width and, if not mono, channel count the
  caller states): decoded with an explicit byte order and sample format, then converted as above.

Other integer widths are rescaled to the 16-bit range (8-bit PCM is unsigned by the WAV convention,
so it is re-centred first). numpy is imported lazily: the package itself only needs IPython.
"""

from __future__ import annotations

from typing import Any

__all__ = ["to_int16", "pcm_to_wf", "FLOAT_FULL_SCALE", "INT16_MAX"]

INT16_MAX = 32767
INT16_MIN = -32768
#: A float sample of this magnitude is full scale (``soundfile`` / ``librosa`` convention).
FLOAT_FULL_SCALE = 1.0
_INT_WIDTHS = (1, 2, 3, 4)
_FLOAT_WIDTHS = (4, 8)


def to_int16(wf: Any, *, float_full_scale: float = FLOAT_FULL_SCALE):
    """A waveform of any numeric dtype as an ``int16`` numpy array (1-D; a 2-D ``(frames, channels)`` input is averaged to mono).

    Floats are taken as ``[-float_full_scale, float_full_scale]``, scaled to the int16 range and clipped
    (never wrapped). ``int16`` passes through; ``uint8`` is re-centred and widened; ``int8`` is widened and
    ``int32`` shifted down to 16 bits. ``int64`` (numpy's default, and what a list of Python ints becomes)
    is taken as int16 values and **refused when any lie outside the int16 range** (a reader that returns 24- or
    32-bit samples as int64 must say so: pass them through ``pcm_to_wf``, or rescale first). NaN becomes 0.

    >>> to_int16([0.0, 0.5, 1.0, -1.0, 2.0]).tolist()
    [0, 16384, 32767, -32767, 32767]
    >>> to_int16([0, 1, -1]).tolist()
    [0, 1, -1]
    """
    import numpy as np

    a = np.asarray(wf)
    if a.ndim == 2:  # (frames, channels), what soundfile returns for multi-channel files
        mono = to_int16(a.reshape(-1), float_full_scale=float_full_scale).reshape(a.shape)
        return np.rint(mono.astype("int32").mean(axis=1)).astype("int16")
    if a.ndim != 1:
        raise ValueError(f"expected a 1-D waveform or a (frames, channels) array; got shape {a.shape}")
    kind, size = a.dtype.kind, a.dtype.itemsize
    if kind == "f":
        scaled = np.nan_to_num(a.astype("float64"), nan=0.0, posinf=np.inf, neginf=-np.inf) / float_full_scale * INT16_MAX
        return np.rint(np.clip(scaled, -INT16_MAX, INT16_MAX)).astype("int16")
    if kind == "u" and size == 1:  # 8-bit WAV PCM is unsigned, centred on 128
        return ((a.astype("int16") - 128) << 8).astype("int16")
    if kind == "i":
        if size == 1:
            return (a.astype("int16") << 8).astype("int16")
        if size == 2:
            return a.astype("int16", copy=False)
        if size == 8:  # numpy's default integer, and what a list of ints becomes: already int16 values
            if a.size and (a.min() < INT16_MIN or a.max() > INT16_MAX):
                raise ValueError("integer samples outside the int16 range: say what they are with pcm_to_wf, or rescale first")
            return a.astype("int16")
        return (a.astype("int64") >> (8 * (size - 2))).astype("int16")  # int32: arithmetic shift keeps the sign
    raise TypeError(f"cannot convert dtype {a.dtype} to int16 samples")


def pcm_to_wf(
    data: bytes, *, sample_rate: int, sample_width: int, sample_format: str = "int",
    byte_order: str = "little", channels: int = 1,
):
    """Decode headerless PCM bytes to ``(int16 waveform, sample_rate)``; multi-channel is averaged to mono.

    ``sample_width`` is in bytes (integers 1, 2, 3 or 4; floats 4 or 8); ``sample_format`` is ``"int"`` or ``"float"``
    (float needs width 4 or 8). 8-bit integer PCM is unsigned, wider is signed two's complement.

    >>> import struct
    >>> wf, sr = pcm_to_wf(struct.pack("<3h", 0, 1000, -1000), sample_rate=8000, sample_width=2)
    >>> wf.tolist(), sr
    ([0, 1000, -1000], 8000)
    """
    import numpy as np

    if sample_format not in ("int", "float"):
        raise ValueError(f"sample_format must be 'int' or 'float'; got {sample_format!r}")
    if byte_order not in ("little", "big"):
        raise ValueError(f"byte_order must be 'little' or 'big'; got {byte_order!r}")
    valid = _FLOAT_WIDTHS if sample_format == "float" else _INT_WIDTHS
    if sample_width not in valid:
        raise ValueError(f"{sample_format} samples are {' or '.join(map(str, valid))} bytes wide; got {sample_width}")
    if sample_rate <= 0 or channels <= 0:
        raise ValueError("sample_rate and channels must be positive")
    frame = sample_width * channels
    if len(data) % frame:
        raise ValueError(f"{len(data)} bytes is not a whole number of {channels}-channel, {sample_width}-byte frames")

    endian = "<" if byte_order == "little" else ">"
    if sample_format == "float":
        samples = np.frombuffer(data, dtype=f"{endian}f{sample_width}").astype("float64")
    elif sample_width == 1:
        samples = np.frombuffer(data, dtype="u1")
    elif sample_width == 3:  # no native 24-bit dtype: pad each sample to 32 bits, keeping the sign
        raw = np.frombuffer(data, dtype="u1").reshape(-1, 3).astype("int32")
        order = raw if byte_order == "little" else raw[:, ::-1]
        value = order[:, 0] | (order[:, 1] << 8) | (order[:, 2] << 16)
        samples = np.where(value >= 1 << 23, value - (1 << 24), value).astype("int32") << 8
    else:
        samples = np.frombuffer(data, dtype=f"{endian}i{sample_width}")
    wf = to_int16(samples)
    if channels > 1:  # interleaved frames: average the channels, in integers
        wf = np.rint(wf.reshape(-1, channels).astype("int32").mean(axis=1)).astype("int16")
    return wf, sample_rate
