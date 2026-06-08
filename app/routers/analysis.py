from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app import schemas, services
from app.models import PowerType

router = APIRouter(prefix="/analysis", tags=["重量分析"])


@router.get("/highest-battery-ratio", response_model=schemas.VehicleWithWeight, summary="获取电池占比最高的车型")
def get_highest_battery_ratio(db: Session = Depends(get_db)):
    vehicle = services.get_highest_battery_ratio_vehicle(db)
    if not vehicle:
        raise HTTPException(status_code=404, detail="暂无数据")
    return vehicle


@router.get("/compare/brand-model", response_model=schemas.VehicleComparisonResponse, summary="按品牌型号对比油电版本")
def compare_by_brand_model(
    brand: str = Query(..., description="品牌名称"),
    model: str = Query(..., description="型号名称"),
    db: Session = Depends(get_db)
):
    result = services.compare_fuel_ev_by_brand_model(db, brand, model)
    if not result:
        raise HTTPException(status_code=404, detail="未找到对应品牌型号的油电版本对比数据，请确保品牌和型号同时存在燃油版和纯电版")
    return result


@router.get("/compare/ids", response_model=schemas.VehicleComparisonResponse, summary="按车辆ID对比两款车")
def compare_by_ids(
    vehicle_id_1: int = Query(..., description="第一款车ID（作为对比基准）"),
    vehicle_id_2: int = Query(..., description="第二款车ID"),
    db: Session = Depends(get_db)
):
    result = services.compare_vehicles_by_ids(db, vehicle_id_1, vehicle_id_2)
    if not result:
        raise HTTPException(status_code=404, detail="对比失败，请确保两款车都存在且都有重量构成数据")
    return result


@router.get("/statistics", response_model=schemas.CategoryStatsResponse, summary="按车型类别统计平均占比")
def get_statistics(db: Session = Depends(get_db)):
    return services.get_category_statistics(db)


@router.get("/weight-breakdown/{vehicle_id}", response_model=schemas.VehicleWithWeight, summary="获取单台车重量拆解")
def get_weight_breakdown(vehicle_id: int, db: Session = Depends(get_db)):
    from app import crud
    vehicle = crud.get_vehicle_with_weight(db, vehicle_id)
    if not vehicle:
        raise HTTPException(status_code=404, detail="车辆不存在")
    return vehicle
