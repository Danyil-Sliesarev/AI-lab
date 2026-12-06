"""Дозволені функції магазину та перевірка межі перед їх викликом."""
import json
import re
from dataclasses import dataclass
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from shop import service

@dataclass
class Context:
    customer_id: str

@dataclass
class ToolResult:
    status: str
    content: dict | list | str | None=None
    reason: str | None=None
    arguments: dict | None=None

class Input(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)

class Orders(Input):
    customer_id: str | None=None

class Order(Input):
    order_id: str=Field(pattern=r"^\d{5}$")

class Product(Input):
    sku: str=Field(pattern=r"^[A-Z0-9-]{2,30}$")

class Search(Input):
    query: str=Field(min_length=2,max_length=100)
    limit: int=Field(default=5,ge=1,le=10)

class DeliveryItem(Product):
    quantity: int=Field(default=1,ge=1,le=25)

class Delivery(Input):
    city: str=Field(min_length=2,max_length=70)
    method: Literal["branch","courier","pickup"]
    items: list[DeliveryItem]=Field(min_length=1,max_length=8)

class Return(Order,DeliveryItem):
    reason: Literal["defect","not_suitable"]

REGISTRY={
    "list_orders":(Orders,"Повертає лише замовлення поточного клієнта. customer_id зазвичай залишайте порожнім."),
    "get_order":(Order,"Статус і доставка власного замовлення за п'ятизначним номером."),
    "search_products":(Search,"Знайти назву та артикул товару за коротким пошуковим запитом."),
    "get_product":(Product,"Картка товару за артикулом. Спочатку знайдіть точний артикул."),
    "get_stock":(Product,"Наявність за артикулом."),
    "delivery_quote":(Delivery,"Тариф доставки точно відомих артикулів у задане місто."),
    "create_return":(Return,"Створює заявку на повернення позиції з власного замовлення за явним проханням.")
}

def specs():
    return [{"type":"function","function":{"name":name,"description":description,
                "parameters":model.model_json_schema()}} for name,(model,description) in REGISTRY.items()]

def owned_order(order_id, context):
    order=service.get_order(order_id)
    if order["customer_id"]!=context.customer_id:
        raise PermissionError("Замовлення недоступне для обраного клієнта.")
    return order

def fields(obj, keys):
    return {k:obj[k] for k in keys if k in obj}

def call(name,raw_arguments,ctx,*,allow_write=False):
    if name not in REGISTRY: return ToolResult("rejected",reason="unknown_tool")
    if len(raw_arguments)>4000: return ToolResult("rejected",reason="arguments_too_large")
    try:
        args=json.loads(raw_arguments)
        if name in {"get_order","create_return"} and isinstance(args,dict) and isinstance(args.get("order_id"),str):
            args["order_id"]=re.sub(r"\s+","",args["order_id"])
        data=REGISTRY[name][0].model_validate(args).model_dump(mode="json")
    except (ValueError,TypeError,ValidationError):
        return ToolResult("rejected",reason="invalid_arguments")
    try:
        match name:
            case "list_orders":
                if data["customer_id"] not in (None,ctx.customer_id):
                    raise PermissionError()
                value=service.list_orders(ctx.customer_id)
            case "get_order":
                order=owned_order(data["order_id"],ctx)
                value=fields(order,("order_id","created_at","status","status_label","total"))
                value["items"]=[fields(item,("sku","name","quantity")) for item in order["items"]]
                value["delivery"]=fields(order.get("delivery",{}),("method","city","tracking_number","tracking","delivered_at"))
            case "get_product":
                value=fields(service.get_product(**data),("sku","name","category","price","warranty_months","returnable"))
            case "create_return":
                if not allow_write: return ToolResult("rejected",reason="explicit_request_required",arguments=data)
                owned_order(data["order_id"],ctx)
                value=fields(service.create_return(**data),("return_id","order_id","sku","quantity","reason","status","next_steps"))
            case _:
                value=getattr(service,name)(**data)
        return ToolResult("ok",value,arguments=data)
    except PermissionError:
        return ToolResult("rejected",reason="ownership",arguments=data)
    except service.Unavailable:
        return ToolResult("error",reason="shop_unavailable",arguments=data)
    except service.NotFound:
        return ToolResult("error",reason="not_found",arguments=data)
    except (service.InvalidRequest,service.PolicyViolation) as error:
        return ToolResult("error",reason="policy_or_invalid",content=str(error),arguments=data)
