import json
from typing import Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, validator

# Importaciones de las nuevas clases de servicio y dominio
from domain.chatbot import ChatbotService
from domain.session_manager import SessionManager
from data.rag_loader import RAGSystem

# -- Modelos de Datos (Pydantic) --

class ChatMessage(BaseModel):
    """Modelo de mensaje del usuario"""
    user_input: str = Field(..., min_length=1, max_length=5000)
    session_id: Optional[str] = None

    @validator('user_input')
    def validate_user_input(cls, v):
        """Valida que el mensaje no esté vacío (solo espacios)"""
        if not v or not v.strip():
            raise ValueError("El mensaje no puede estar vacío")
        return v.strip()

# -- Ciclo de Vida de la Aplicación --

# Diccionario para mantener las instancias de los servicios
service_instances = {}

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Gestiona el ciclo de vida de la aplicación.
    Inicializa los servicios al arrancar y los limpia al apagar.
    """
    print("Iniciando servicios...")
    # 1. Inicializar el sistema RAG
    rag_system = RAGSystem()
    rag_system.setup()
    
    # 2. Inicializar el gestor de sesiones
    session_manager = SessionManager()
    
    # 3. Inicializar el servicio de chatbot con las depñendencias
    chatbot_service = ChatbotService(
        retriever=rag_system.get_retriever(),
        session_manager=session_manager
    )
    
    # Almacenar instancias para ser usadas por los endpoints
    service_instances['chatbot_service'] = chatbot_service
    print("Servicios listos.")
    
    yield
    
    # Código de limpieza al apagar (si fuera necesario)
    service_instances.clear()
    print("Servicios detenidos.")


# -- Inicialización de la App FastAPI --

app = FastAPI(
    title="Chatbot Emocional API",
    description="API para chatbot de apoyo emocional con arquitectura por capas.",
    version="1.1.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# -- Endpoints de la API --

@app.get("/health")
async def health_check():
    """Verifica que la API esté funcionando."""
    return {"status": "healthy", "version": app.version}


@app.post("/chat/stream")
async def chat_stream_endpoint(request: Request, message: ChatMessage):
    """
    Endpoint principal para chatear con el bot.
    Soporta streaming (SSE) o respuesta JSON única.
    """
    chatbot_service = service_instances.get('chatbot_service')
    if not chatbot_service:
        raise HTTPException(status_code=503, detail="Servicio no disponible.")
        
    session_id = chatbot_service.session_manager.get_or_create_session_id(message.session_id)
    accept_header = request.headers.get("accept", "")

    def generate_sse_events():
        """Generador para la respuesta en streaming (SSE)."""
        try:
            for chunk in chatbot_service.stream_response(message.user_input, session_id):
                yield f"data: {json.dumps({'message': chunk})}\n\n"
        except Exception as e:
            error_message = f"Error en el stream: {e}"
            yield f"data: {json.dumps({'error': error_message})}\n\n"

    if "text/event-stream" in accept_header:
        # Respuesta con Server-Sent Events
        return StreamingResponse(
            generate_sse_events(),
            media_type="text/event-stream",
            headers={"x-session-id": session_id}
        )
    else:
        # Respuesta JSON completa
        try:
            full_response = "".join(chatbot_service.stream_response(message.user_input, session_id))
            return JSONResponse(
                content={"message": full_response, "session_id": session_id},
                headers={"x-session-id": session_id}
            )
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Error al procesar el mensaje: {e}")