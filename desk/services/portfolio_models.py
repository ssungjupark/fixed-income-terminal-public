from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID
from pydantic import Field, model_validator
from services.contracts import StrictModel

Currency=Literal['KRW','USD']
Number=Annotated[Decimal,Field(max_digits=22,decimal_places=8,allow_inf_nan=False)]
Positive=Annotated[Number,Field(gt=0)]
Nonnegative=Annotated[Number,Field(ge=0)]
Text=Annotated[str,Field(min_length=1,max_length=160)]

class Book(StrictModel):
    name:Text
    base_ccy:Currency='KRW'
    namespace:Literal['actual','synthetic']='actual'

class Cash(StrictModel):
    day:date
    currency:Currency
    amount:Number
    @model_validator(mode='after')
    def nonzero(self):
        if not self.amount:raise ValueError('금액을 입력하세요')
        return self

class Instrument(StrictModel):
    day:date
    bond_id:Text
    version_id:int=Field(gt=0)
    face:Positive

class Trade(Instrument):
    settle:date
    side:Literal['buy','sell']
    basis:Literal['clean','dirty']
    price:Positive
    ai:Nonnegative
    fee:Nonnegative=Decimal(0)
    reference:Text
    @model_validator(mode='after')
    def settlement(self):
        if self.settle<self.day or (self.basis=='dirty' and self.price<=self.ai):
            raise ValueError('결제일 또는 가격/경과이자 확인')
        return self

class Correction(Trade):
    reason:Text

class Reserve(Instrument):
    release:date
    reference:Text

class Reversal(StrictModel):
    reason:Text

class Mark(StrictModel):
    version_id:int=Field(gt=0)
    day:date
    basis:Literal['clean','dirty']
    price:Positive
    ai:Nonnegative
    reference:Text
    @model_validator(mode='after')
    def clean_positive(self):
        if self.basis=='dirty' and self.price<=self.ai:raise ValueError('Dirty 가격은 경과이자보다 커야 합니다')
        return self

class FX(StrictModel):
    currency:Currency
    day:date
    rate:Positive
    reference:Text

class Benchmark(StrictModel):
    name:Text
    currency:Currency
    day:date
    level:Positive
    basis:Literal['total_return','price_index']='total_return'

class Closing(StrictModel):
    day:date
    marks:list[Mark]=Field(default_factory=list,max_length=200)
    fx:list[FX]=Field(default_factory=list,max_length=2)
    benchmark:Benchmark|None=None
    snapshot_id:UUID|None=None
    curve_id:Text|None=None
    scenario_id:Text|None=None
    @model_validator(mode='after')
    def unique(self):
        if len({m.version_id for m in self.marks})!=len(self.marks) or len({f.currency for f in self.fx})!=len(self.fx):
            raise ValueError('중복 평가가 또는 환율')
        return self
