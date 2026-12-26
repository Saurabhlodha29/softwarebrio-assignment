from fastapi import FastAPI
from pydantic import BaseModel, Field, field_validator

from cli import enrich
from domains import normalize_domain

app = FastAPI(title="LeadLens")


class Request(BaseModel):
    domains: list[str] = Field(min_length=1, max_length=10, examples=[["example.org", "example.com"]])

    @field_validator("domains")
    @classmethod
    def validate_domains(cls, values: list[str]) -> list[str]:
        return list(dict.fromkeys(normalize_domain(value) for value in values))


@app.post("/api/v1/enrich")
async def run(request: Request):
    return await enrich(request.domains)
