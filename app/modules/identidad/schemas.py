from pydantic import BaseModel


class Yo(BaseModel):
    persona_id: int
    nombres: str
    apellido_paterno: str
    apellido_materno: str
    correo: str
    roles: list[str]
