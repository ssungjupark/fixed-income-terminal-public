from datetime import date
from decimal import Decimal
from uuid import UUID
from typing import Annotated, Literal
from pydantic import Field, model_validator
from services.contracts import StrictModel
from services.portfolio_models import Positive, Nonnegative, Number, Currency, Text

Haircut=Annotated[Number,Field(ge=0,lt=100)]
Basis=Literal['ACT/365F','ACT/360']

class Collateral(StrictModel):
    version_id:int=Field(gt=0)
    lot:int|None=Field(default=None,gt=0)
    face:Positive
    dirty:Positive
    haircut_pct:Haircut
    fx:Positive|None=None

class Contract(StrictModel):
    snapshot_id:UUID|None=None
    day:date
    end:date
    direction:Literal['borrow','lend']
    currency:Currency
    counterparty:Text
    reference:Text
    principal:Positive
    rate_pct:Number
    basis:Basis
    asset_principal:Nonnegative|None=None
    asset_rate:Number|None=None
    threshold:Nonnegative=Decimal(0)
    mta:Nonnegative=Decimal(0)
    collateral:list[Collateral]=Field(min_length=1,max_length=100)

    @model_validator(mode='after')
    def dates(self):
        if (self.asset_rate is None)!=(self.asset_principal is None) or (self.direction=='lend' and self.asset_rate is not None):
            raise ValueError('차입 약정의 비교 운용원금과 운용금리를 함께 입력하세요')
        if self.day>=self.end:raise ValueError('환매일은 기산일 이후여야 합니다')
        return self

class Replace(StrictModel):
    snapshot_id:UUID|None=None
    day:date
    repo_seq:int=Field(gt=0)
    reference:Text
    collateral:list[Collateral]=Field(min_length=1,max_length=100)

class MarginEvent(StrictModel):
    day:date
    repo_seq:int=Field(gt=0)
    action:Literal['notice','settle','return']
    amount:Positive
    reference:Text

class Stress(StrictModel):
    day:date
    horizon:int=Field(default=30,ge=1,le=366)
    currency:Currency
    floor:Nonnegative=Decimal(0)
    rollover_pct:Annotated[Number,Field(ge=0,le=100)]=Decimal(0)
    rate_bp:Number=Decimal(0)
    price_pct:Annotated[Number,Field(gt=-100)]=Decimal(0)
    haircut_pp: Number=Decimal(0)
    new_haircut:Haircut=Decimal(3)
    marks:dict[int,Positive]=Field(default_factory=dict)
    fx:dict[Currency,Positive]=Field(default_factory=dict)
    opening:Nonnegative|None=None

class Example(StrictModel):
    principal:Positive=Decimal(100000000)
    rate_pct:Number=Decimal('3.65')
    basis:Basis='ACT/365F'
    days:int=Field(default=7,ge=1,le=366)
    market:Nonnegative=Decimal(102000000)
    haircut_pct:Haircut=Decimal(3)
    threshold:Nonnegative=Decimal(0)
    mta:Nonnegative=Decimal(0)
    asset_principal:Nonnegative=Decimal(102000000)
    asset_rate:Number=Decimal(4)
    opening:Nonnegative=Decimal(20000000)
