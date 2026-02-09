from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from datetime import date
import httpx
from lxml import etree
from typing import List, Optional

app = FastAPI(title="АРМ ПК Энергия (Python прокси)")


# --- Модели данных ---
class ValidateUserRequest(BaseModel):
    Login: str
    Password: str


class ArmRequest(BaseModel):
    Login: str
    Password: str
    OperationDate: date
    Variant: int  # 1=оперативные, 4=месячные


class ArmSaveRequest(BaseModel):
    Login: str
    Password: str
    OperationDate: date
    Variant: int
    Data: dict  # упрощённо, в реальности сложная структура


class ArmFactor(BaseModel):
    EntityId: str
    FactorId: str
    Name: str
    PreventNegative: bool


class ArmValue(BaseModel):
    Id: str
    Value: float
    FactorId: str
    EntityId: str


class ArmEntity(BaseModel):
    Id: str
    Code: str
    Name: str
    Values: List[ArmValue]


# --- Конфигурация ---
SOAP_URL = "https://energy.so-ups.ru/Energy2010/webservices/armservice.asmx"
SOAP_HEADERS = {"Content-Type": "text/xml; charset=utf-8"}


# --- Вспомогательные функции для SOAP ---
def build_soap_body(method: str, data: dict) -> str:
    """Создаёт SOAP-сообщение"""
    body = f"""
    <soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"
                   xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
                   xmlns:xsd="http://www.w3.org/2001/XMLSchema">
        <soap:Body>
            <{method} xmlns="http://tempuri.org/">
                {dict_to_xml(data, method)}
            </{method}>
        </soap:Body>
    </soap:Envelope>
    """
    return body.strip()


def dict_to_xml(data: dict, root_tag: str) -> str:
    """Простое преобразование dict в XML (для примера)"""
    xml_parts = []
    for key, value in data.items():
        if isinstance(value, dict):
            xml_parts.append(f"<{key}>{dict_to_xml(value, key)}</{key}>")
        else:
            xml_parts.append(f"<{key}>{value}</{key}>")
    return "".join(xml_parts)


def parse_soap_response(xml_str: str, tag: str) -> dict:
    """Извлекает данные из SOAP-ответа (упрощённо)"""
    root = etree.fromstring(xml_str)
    ns = {"soap": "http://schemas.xmlsoap.org/soap/envelope/"}
    body = root.find(".//soap:Body", namespaces=ns)
    if body is not None:
        response = body[0]
        data = {}
        for element in response.iter():
            if element.text and element.tag.endswith(tag.split("}")[-1]):
                data[element.tag.split("}")[-1]] = element.text
        return data
    return {}


# --- API эндпоинты (REST -> SOAP прокси) ---
@app.post("/validate_user")
async def validate_user(request: ValidateUserRequest):
    """Проверка пользователя"""
    soap_data = {
        "ValidateUserRequest": {
            "Login": request.Login,
            "Password": request.Password,
        }
    }
    soap_body = build_soap_body("ValidateUser", soap_data)

    async with httpx.AsyncClient() as client:
        response = await client.post(
            SOAP_URL, content=soap_body, headers=SOAP_HEADERS
        )

    result = parse_soap_response(response.text, "IsValid")
    return {"is_valid": result.get("IsValid") == "true"}


@app.post("/get_data")
async def get_data(request: ArmRequest):
    """Получение данных"""
    soap_data = {
        "ArmRequest": {
            "Login": request.Login,
            "Password": request.Password,
            "OperationDate": request.OperationDate.strftime("%d.%m.%Y"),
            "Variant": request.Variant,
        }
    }
    soap_body = build_soap_body("GetData", soap_data)

    async with httpx.AsyncClient() as client:
        response = await client.post(
            SOAP_URL, content=soap_body, headers=SOAP_HEADERS
        )

    # В реальности здесь нужно парсить сложную структуру ArmResponse
    return {"status": "data_received", "raw_response": response.text[:500]}


@app.post("/save_data")
async def save_data(request: ArmSaveRequest):
    """Сохранение данных"""
    soap_data = {
        "ArmSaveRequest": {
            "Login": request.Login,
            "Password": request.Password,
            "OperationDate": request.OperationDate.strftime("%d.%m.%Y"),
            "Variant": request.Variant,
            "Data": request.Data,  # упрощённо
        }
    }
    soap_body = build_soap_body("SaveData", soap_data)

    async with httpx.AsyncClient() as client:
        response = await client.post(
            SOAP_URL, content=soap_body, headers=SOAP_HEADERS
        )

    return {"status": "data_sent", "response_status": response.status_code}


# --- Запуск ---
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
