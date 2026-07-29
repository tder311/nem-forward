from pydantic import BaseModel
from typing import List, Optional, Dict, Any


class PriceForecastResponse(BaseModel):
    region: str
    data: List[Dict[str, Any]]  # [{interval_datetime, predicted_price, p10, p90}, ...]
    count: int
    horizon_intervals: int
    model_trained_at: Optional[str] = None
    message: str


class ForecastAccuracyStats(BaseModel):
    n: int
    mae: Optional[float] = None
    coverage_n: int
    p10_p90_coverage: Optional[float] = None
    spike_n: int
    spike_recall: Optional[float] = None


class ForecastAccuracyBucket(ForecastAccuracyStats):
    lead_bucket_hours: float


class ForecastAccuracyResponse(BaseModel):
    region: str
    days: int
    buckets: List[ForecastAccuracyBucket]
    overall: ForecastAccuracyStats
    message: str
