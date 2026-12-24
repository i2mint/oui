"""Audio helpers for multi-time visualization."""

import io
import os
from pathlib import PurePath
from collections.abc import Iterable
from oui.multi_time_vis.base import single_time_vis

CHANNEL_TYPES = ['audio', 'data']

DFLT_SR = 44100
DFLT_CHART_TYPE = 'spectrogram'
MAX_WF_LEN_FOR_SPECTROGRAMS = 44100 * 3600 / 2  # would be half an hour at 44100 Hz
DFLT_ENABLE_PLAYBACK = True
DFLT_HEIGHT = 100
DFLT_PARAMS = None


# The convenience function
def jsobj_of_audio(src,
                   chart_type=None,
                   enable_playback=DFLT_ENABLE_PLAYBACK,
                   height=DFLT_HEIGHT,
                   params=DFLT_PARAMS,
                   title=None,
                   subtitle='',
                   **kwargs):
    """Make a (jupyter displayable) jsobj from an audio source, flexibly.

    :param src: some recognized source of audio.
        At this point: waveform (list/array of int samples), (wf, sr), filepath, bytes, file-like object
    :param chart_type: The chart type to render, either 'peaks' or 'spectrogram'
    :param enable_playback: Whether to enable playback on double click (default True)
    :param height: The height of the chart in pixels (default 50)
    :param params: Extra rendering parameters, currently unused
    :param title: The title to display, defaults to the filename
    :param subtitle: An optional subtitle to display under the title
    :param kwargs: extra kwargs to be passed on to Javascript object constructor
    :return:
    """
    if isinstance(src, bytes):
        src = io.BytesIO(src)
    if isinstance(src, (str, io.IOBase, PurePath)):
        return file_to_jsobj(src, chart_type, enable_playback, height, params, title, subtitle, **kwargs)
    elif isinstance(src, Iterable):
        return wfsr_to_jsobj(src, chart_type, enable_playback, height, params, title, subtitle, **kwargs)
    else:
        raise TypeError(f"Unrecognized src type: {type(src)}")


def wfsr_to_src_spec(wf, sr=44100):
    duration_s = len(wf) / sr

    return {
        'type': 'audio',
        'wf': _cast_wf(wf),
        'sr': sr,
        'bt': 0,
        'tt': int(duration_s * 1000000)
    }


# The base function
def wfsr_to_jsobj(
        src,
        chart_type=None,
        enable_playback=DFLT_ENABLE_PLAYBACK,
        height=DFLT_HEIGHT,
        params=DFLT_PARAMS,
        title=None,
        subtitle='',
        **kwargs):
    """Make a (jupyter displayable) jsobj from a (waveform, sample rate)  or just waveform source

    :param src
    :param wf: Waveform. An iterable of ints
    :param sr: Sample rate. An int.
    :param chart_type: The chart type to render, either 'peaks' (default) or 'spectrogram'
    :param enable_playback: Whether to enable playback on double click (default True)
    :param height: The height of the chart in pixels (default 50)
    :param params: Extra rendering parameters, currently unused
    :param title: The title to display, defaults to the filename
    :param subtitle: An optional subtitle to display under the title
    :param kwargs: extra kwargs to be passed on to Javascript object constructor
    :return:
    """
    if isinstance(src, tuple) and len(src) == 2:  # then assume it's a (wf, sr):
        wf, sr = src
    else:
        wf = src
        sr = DFLT_SR
    if chart_type is None:
        if len(wf) > MAX_WF_LEN_FOR_SPECTROGRAMS:
            chart_type = 'peaks'
        else:
            chart_type = 'spectrogram'
    src_spec = wfsr_to_src_spec(wf, sr)
    title = title or ''
    return single_time_vis(src_spec,
                           bt=src_spec['bt'],
                           tt=src_spec['tt'],
                           chart_type=chart_type,
                           enable_playback=enable_playback,
                           height=height,
                           params=params,
                           title=title,
                           subtitle=subtitle,
                           **kwargs)


# A function for file-like sources
def file_to_jsobj(src,
                  chart_type=DFLT_CHART_TYPE,
                  enable_playback=DFLT_ENABLE_PLAYBACK,
                  height=DFLT_HEIGHT,
                  params=DFLT_PARAMS,
                  title=None,
                  subtitle='',
                  **kwargs
                  ):
    """Renders a time visualization of a WAV file from its file.

    :param src: The filepath str (or posix path) or file-like object (e.g. open file, or BytesIO object)
    :param chart_type: The chart type to render, either 'peaks' (default) or 'spectrogram'
    :param enable_playback: Whether to enable playback on double click (default True)
    :param height: The height of the chart in pixels (default 50)
    :param params: Extra rendering parameters, currently unused
    :param title: The title to display, defaults to the filename
    :param subtitle: An optional subtitle to display under the title
    :param kwargs: extra kwargs to be passed on to Javascript object constructor
    """
    import soundfile

    wfsr = soundfile.read(src, dtype='int16')
    if title is None and isinstance(src, str):
        title = os.path.basename(src)
    return wfsr_to_jsobj(wfsr,
                         chart_type=chart_type,
                         enable_playback=enable_playback,
                         height=height,
                         params=params,
                         title=title,
                         subtitle=subtitle,
                         **kwargs
                         )


render_wav_file = file_to_jsobj  # back-compatibility alias


def pcm_to_jsobj(
        data,
        *,
        sample_rate,
        sample_width,
        sample_format='int',
        byte_order='little',
        channels=1,
        **jsobj_kwargs):
    """Make a (jupyter displayable) jsobj from headerless PCM bytes.

    There is no header to read, so the caller states the format: ``sample_rate`` (Hz), ``sample_width``
    (bytes: 1, 2, 3, 4 for integers, 4 or 8 for floats), and optionally ``sample_format``
    (``'int'`` or ``'float'``), ``byte_order`` and ``channels`` (averaged to mono). See
    :func:`oui.multi_time_vis.pcm.pcm_to_wf`. Other keyword arguments go to :func:`wfsr_to_jsobj`.
    """
    from oui.multi_time_vis.pcm import pcm_to_wf

    wf, sr = pcm_to_wf(data, sample_rate=sample_rate, sample_width=sample_width,
                       sample_format=sample_format, byte_order=byte_order, channels=channels)
    return wfsr_to_jsobj((wf, sr), **jsobj_kwargs)


def _is_float_data(wf):
    """Whether ``wf`` holds floats (a float numpy array, or a sequence with any Python float)."""
    dtype = getattr(wf, 'dtype', None)
    if dtype is not None:
        return dtype.kind == 'f'
    return isinstance(wf, (list, tuple)) and any(isinstance(x, float) for x in wf)


#: More columns than this are frames: the array is ``(channels, frames)``.
MAX_CHANNELS = 64


def _cast_wf(wf):
    """Cast wf to a list of ints.

    Mono integer data is passed through untouched, as it always was (the component takes int16 values).
    Float data is converted (scaled to int16 and clipped) and a ``(frames, channels)`` array, what a
    stereo file is read as, is averaged to mono, see :func:`oui.multi_time_vis.pcm.to_int16`
    (that is the one place numpy is needed). Other integer widths and raw bytes have an explicit,
    format-stating path: :func:`pcm_to_jsobj`.
    """
    is_float = _is_float_data(wf)
    if is_float or getattr(wf, 'ndim', 1) == 2:
        from oui.multi_time_vis.pcm import to_int16

        if getattr(wf, 'ndim', 1) == 2:
            frames, channels = wf.shape
            # No audio has this many channels; a few frames of a few channels is a short clip.
            if 0 < frames < channels and channels > MAX_CHANNELS:
                raise ValueError(
                    f"expected a (frames, channels) array; got shape {wf.shape}: transpose it"
                )
            if not is_float:  # int16 values in any integer type, as in the mono case
                wf = wf.astype('int64')
        return to_int16(wf).tolist()
    if not isinstance(wf, list):
        if str(type(wf)) == "<class 'numpy.ndarray'>":
            # see https://stackoverflow.com/questions/2060628/reading-wav-files-in-python
            wf = wf.tolist()  # list(wf) does not convert int16 to int
        else:
            wf = list(wf)  # fallback
    if len(wf) > 0:
        assert isinstance(wf[0], int), f"first element of wf wasn't an int, but a {type(wf[0])}"
    return wf
