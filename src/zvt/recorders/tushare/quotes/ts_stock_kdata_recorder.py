# -*- coding: utf-8 -*-

import os
import pandas as pd

try:
	import tushare as ts
except Exception as _e:
	ts = None

from zvt import zvt_config
from zvt.api.kdata import generate_kdata_id, get_kdata_schema
from zvt.contract import IntervalLevel, AdjustType
from zvt.contract.recorder import FixedCycleDataRecorder
from zvt.domain import Stock, StockKdataCommon
from zvt.utils.pd_utils import pd_is_not_null
from zvt.utils.time_utils import to_date_time_str, TIME_FORMAT_DAY, TIME_FORMAT_ISO8601


class TsChinaStockKdataRecorder(FixedCycleDataRecorder):
	entity_provider = "tushare"
	entity_schema = Stock

	provider = "tushare"
	data_schema = StockKdataCommon

	def __init__(
		self,
		force_update=True,
		sleeping_time=10,
		exchanges=None,
		entity_id=None,
		entity_ids=None,
		code=None,
		codes=None,
		day_data=False,
		entity_filters=None,
		ignore_failed=True,
		real_time=False,
		fix_duplicate_way="ignore",
		start_timestamp=None,
		end_timestamp=None,
		level=IntervalLevel.LEVEL_1DAY,
		kdata_use_begin_time=False,
		one_day_trading_minutes=24 * 60,
		adjust_type=AdjustType.qfq,
		return_unfinished=False,
	) -> None:
		level = IntervalLevel(level)
		adjust_type = AdjustType(adjust_type)
		self.data_schema = get_kdata_schema(entity_type="stock", level=level, adjust_type=adjust_type)
		self._ts_level = self._to_ts_period(level)

		super().__init__(
			force_update,
			sleeping_time,
			exchanges,
			entity_id,
			entity_ids,
			code,
			codes,
			day_data,
			entity_filters,
			ignore_failed,
			real_time,
			fix_duplicate_way,
			start_timestamp,
			end_timestamp,
			level,
			kdata_use_begin_time,
			one_day_trading_minutes,
			return_unfinished,
		)

		self.adjust_type = adjust_type

		token = os.getenv("TUSHARE_TOKEN") or zvt_config.get("tushare_token")
		if ts is None:
			raise RuntimeError("tushare is not installed: pip install tushare")
		if not token:
			raise RuntimeError("TUSHARE_TOKEN is not configured in env or config.json (tushare_token)")
		# set token and init pro
		ts.set_token(token)
		self._pro = ts.pro_api()

	def _to_ts_period(self, level: IntervalLevel) -> str:
		if level >= IntervalLevel.LEVEL_1WEEK:
			return "W"
		return "D"

	def _to_ts_code(self, entity: Stock) -> str:
		# tushare pro uses code.suffix format
		# sh -> SH, sz -> SZ
		suffix = entity.exchange.upper()
		return f"{entity.code}.{suffix}"

	def generate_domain_id(self, entity, original_data):
		return generate_kdata_id(entity_id=entity.id, timestamp=original_data["timestamp"], level=self.level)

	def record(self, entity, start, end, size, timestamps):
		# tushare pro daily/weekly: pro_bar
		ts_code = self._to_ts_code(entity)
		start_date = to_date_time_str(start, fmt=TIME_FORMAT_DAY) if start is not None else None
		end_date = to_date_time_str(self.end_timestamp, fmt=TIME_FORMAT_DAY) if self.end_timestamp is not None else None

		# adj options: None, qfq, hfq in tushare
		adj = None
		if self.adjust_type == AdjustType.qfq:
			adj = "qfq"
		elif self.adjust_type == AdjustType.hfq:
			adj = "hfq"

		# Fetch data
		if self._ts_level == "D":
			df = ts.pro_bar(ts_code=ts_code, start_date=start_date, end_date=end_date, adj=adj)
		else:
			df = ts.pro_bar(ts_code=ts_code, start_date=start_date, end_date=end_date, freq="W", adj=adj)

		if pd_is_not_null(df):
			# normalize columns
			df.rename(
				columns={
					"trade_date": "timestamp",
					"vol": "volume",
					"amount": "turnover",
				},
				inplace=True,
			)
			# tushare returns date string like YYYYMMDD
			df["timestamp"] = pd.to_datetime(df["timestamp"]) if "timestamp" in df.columns else pd.to_datetime(df.index)
			df["name"] = entity.name
			df["entity_id"] = entity.id
			df["provider"] = self.provider
			df["level"] = self.level.value
			df["code"] = entity.code

			def _gen_id(se):
				if self.level >= IntervalLevel.LEVEL_1DAY:
					return "{}_{}".format(se["entity_id"], to_date_time_str(se["timestamp"], fmt=TIME_FORMAT_DAY))
				else:
					return "{}_{}".format(se["entity_id"], to_date_time_str(se["timestamp"], fmt=TIME_FORMAT_ISO8601))

			df["id"] = df[["entity_id", "timestamp"]].apply(_gen_id, axis=1)
			df.drop_duplicates(subset="id", keep="last", inplace=True)
			from zvt.contract.api import df_to_db

			df_to_db(df=df, data_schema=self.data_schema, provider=self.provider, force_update=self.force_update)
		return None


__all__ = ["TsChinaStockKdataRecorder"]