import os
from langchain_ollama.llms import OllamaLLM

from langchain_together import ChatTogether

from langchain.chains import ConversationalRetrievalChain
from langchain.prompts import PromptTemplate
from langchain_core.callbacks import CallbackManager
from langchain.callbacks.streaming_stdout import StreamingStdOutCallbackHandler
from domain.prompts import CHATBOT_PROMPT_TEMPLATE, GREETING_MESSAGES, detect_name_from_input
from typing import Generator

class ChatbotService:
  
    # Inicialización del servicio de chatbot
    def __init__(self, retriever, session_manager):

        self.retriever = retriever               # Configurar el recuperador de documentos
        self.session_manager = session_manager   # Configurar el gestor de sesiones
        
    # Procesamiento de mensajes del usuario con respuesta en streaming
    def stream_response(self, user_input: str, session_id: str = None) -> Generator[str, None, None]:
        """
        Procesa un mensaje del usuario y genera respuesta en streaming.
        
        Args:
            user_input: Mensaje del usuario
            session_id: ID de la sesión (se crea uno si no existe)
            
        Yields:
            Fragmentos de la respuesta del chatbot
        """
        session_id = self.session_manager.get_or_create_session_id(session_id)
        
        if not self.session_manager.has_name(session_id):
            name = detect_name_from_input(user_input)
            if name:
                self.session_manager.save_name(session_id, name)
            else:
                yield GREETING_MESSAGES["ask_name"]
                return
        
        if not self.session_manager.has_greeted(session_id):
            nombre = self.session_manager.get_name(session_id)
            self.session_manager.mark_as_greeted(session_id)
            yield GREETING_MESSAGES["welcome"].format(nombre=nombre)
            return
            
        memory = self.session_manager.get_or_create_memory(session_id)
        
        prompt = PromptTemplate.from_template(CHATBOT_PROMPT_TEMPLATE)

        BASE_MODEL = "meta-llama/Meta-Llama-3.1-8B-Instruct-Turbo" 
        MY_ADAPTER = "Jordanqaqqqasdas/chatbot-emocional-v2"
        
        llm = ChatTogether(
            together_api_key=os.getenv("TOGETHER_API_KEY", "tgp_v1_KHQ5FoiYSuMNXdiktRDvO1j7S48KsKFuwWzcwVez8wg"),
            model=BASE_MODEL,
            temperature=0.6,
            max_tokens=300,

        )
        
        qa_chain = ConversationalRetrievalChain.from_llm(
            llm=llm,
            retriever=self.retriever,
            memory=memory,
            combine_docs_chain_kwargs={"prompt": prompt},
            return_source_documents=False
        )
        
        try:
            response_stream = qa_chain.stream({"question": user_input})
            for chunk in response_stream:
                content = chunk.get("answer", "")
                if content:
                    yield content
        except Exception as e:
            yield f"Lo siento, ocurrió un error al procesar tu mensaje: {str(e)}"