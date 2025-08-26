# -*- coding: utf-8 -*-

# export interface in __all__ which contains __all__ of its sub modules

# import all from submodule quotes/ts_stock_kdata_recorder
from .quotes.ts_stock_kdata_recorder import *
from .quotes.ts_stock_kdata_recorder import __all__ as _ts_stock_kdata_recorder_all

__all__ = []
__all__ += _ts_stock_kdata_recorder_all