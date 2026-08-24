from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    app: str
    version: str


class ReadinessComponent(BaseModel):
    name: str
    ok: bool
    detail: str | None = None


class ReadinessResponse(BaseModel):
    ready: bool
    components: list[ReadinessComponent]


class Page(BaseModel):
    total: int
    limit: int = Field(ge=1, le=200)
    offset: int = Field(ge=0)
