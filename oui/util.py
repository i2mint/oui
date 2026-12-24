"""General utilities."""

import json


def to_js(value) -> str:
    """``value`` as a JavaScript literal, to paste into the source of a cell's script.

    Python's own ``str`` writes ``True``, ``None``, ``nan`` and, with numpy 2,
    ``np.float64(0.5)``, which JavaScript cannot read. Anything with a ``tolist``
    (numpy scalars and arrays, pandas series) is written as the plain values it holds.
    A ``<`` is written as its code, so that no text in a value can end the script.

    >>> to_js({'title': 'True or None', 'on': True, 'missing': None, 'gap': float('nan')})
    '{"title": "True or None", "on": true, "missing": null, "gap": NaN}'
    >>> to_js(object())
    Traceback (most recent call last):
      ...
    TypeError: cannot write a value of type object as JavaScript
    """

    def plain(x):
        if hasattr(x, 'tolist'):
            value = x.tolist()
            if type(value) is not type(x):  # numpy's longdouble returns itself
                return value
        raise TypeError(f'cannot write a value of type {type(x).__name__} as JavaScript')

    return json.dumps(value, default=plain).replace('<', '\\u003c')


class ModuleNotFoundIgnore:
    def __enter__(self):
        pass

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is ModuleNotFoundError:
            pass
        return True


class ModuleNotFoundManager:
    """(Context) managing ModuleNotFoundErrors (ignore, log, or other creative uses...)

    Specifying no arguments will result in ignoring whole block silently

    >>> with ModuleNotFoundManager():
    ...     import i_do_not_exist

    Specifying a message will result in calling the log_func (default is ``print``) with msg as the argument.

    >>> with ModuleNotFoundManager("That module does not exist"):
    ...     import i_do_not_exist.either
    That module does not exist

    """

    def __init__(self, msg=None, log_func=print):
        self.msg = msg
        self.log_func = log_func

    def __enter__(self):
        pass

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is ModuleNotFoundError:
            if self.msg is not None:
                self.log_func(self.msg)
        return True
