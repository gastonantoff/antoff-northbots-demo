"""Servicio público mínimo para el webhook de Instagram.

Este módulo se despliega separado del portal privado de la fábrica. Expone
solamente el endpoint que Meta necesita para verificar y entregar mensajes;
las credenciales se leen desde variables de entorno del proveedor de hosting.
"""

import json

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse

from conector_instagram import (
    enviar_mensaje_instagram,
    extraer_mensajes_instagram,
    obtener_estado_conector,
    procesar_evento_instagram,
    responder_con_asistente_instagram,
    verificar_firma_evento,
    verificar_token_webhook,
)


app = FastAPI(title="ANT0FF Northbots · Instagram webhook")


@app.get("/", include_in_schema=False)
def inicio():
    """Comprobación segura para el alojamiento."""
    return {"servicio": "webhook_instagram", "estado": "activo"}


@app.get("/salud")
def salud():
    """Indica preparación sin revelar credenciales."""
    estado = obtener_estado_conector()
    return {
        "servicio": "webhook_instagram",
        "estado": estado["estado"],
        "asistente_configurado": estado["asistente_configurado"],
    }


@app.get("/webhooks/instagram")
async def verificar_webhook_instagram(request: Request):
    """Responde al desafío inicial de verificación enviado por Meta."""
    parametros = request.query_params
    modo = parametros.get("hub.mode")
    token = parametros.get("hub.verify_token")
    desafio = parametros.get("hub.challenge")

    if modo == "subscribe" and verificar_token_webhook(token):
        return PlainTextResponse(desafio or "")

    raise HTTPException(
        status_code=403,
        detail="No se pudo verificar el webhook de Instagram.",
    )


@app.post("/webhooks/instagram")
async def recibir_evento_instagram(request: Request):
    """Valida un evento de Meta y responde los mensajes de texto recibidos."""
    cuerpo = await request.body()
    firma = request.headers.get("x-hub-signature-256")

    if not verificar_firma_evento(cuerpo, firma):
        raise HTTPException(
            status_code=403,
            detail="Firma de Instagram no válida.",
        )

    try:
        evento = json.loads(cuerpo)
    except json.JSONDecodeError as error:
        raise HTTPException(
            status_code=400,
            detail="El evento de Instagram no contiene JSON válido.",
        ) from error

    resultado = procesar_evento_instagram(evento)
    if not resultado["aceptado"]:
        raise HTTPException(status_code=422, detail=resultado)

    respuestas = []
    for mensaje in extraer_mensajes_instagram(evento):
        texto_respuesta = responder_con_asistente_instagram(
            mensaje["remitente_id"],
            mensaje["texto"],
        )
        envio = enviar_mensaje_instagram(
            mensaje["remitente_id"],
            texto_respuesta,
        )
        respuestas.append({"enviado": envio["enviado"]})

    return JSONResponse(
        content={
            "estado": "EVENTO_RECIBIDO",
            "mensajes_procesados": len(respuestas),
            "respuestas": respuestas,
        }
    )
