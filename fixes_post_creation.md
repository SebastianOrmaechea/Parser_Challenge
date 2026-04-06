# Fixes post-creation

## Fix 1: Vertex AI schema — `exclusiveMinimum` not supported

**Error:**
```
Failed to parse properties field: Message type "google.cloud.aiplatform.v1beta1.Schema"
has no field named "exclusiveMinimum" at "Schema.properties[total_amount]".
```

**Causa:**
Pydantic convierte `Field(..., gt=0)` a `exclusiveMinimum` en el JSON Schema estándar.
Vertex AI no soporta ese campo en su implementación de `response_schema`.

**Fix (`app/models.py`):**
Se agregó la función `_strip_unsupported()` que elimina `exclusiveMinimum` y `exclusiveMaximum`
del schema antes de enviárselo a Gemini. Se llama desde `json_schema_for_llm()` como paso final.

**Campos afectados:**
- `DocumentData.total_amount` — `gt=0`
- `LineItem.quantity` — `gt=0`
