"""Pipecat pipeline for the Spell Bee Voice Bot."""

from __future__ import annotations

import os

from loguru import logger
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.audio.vad.vad_analyzer import VADParams
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.runner import PipelineRunner
from pipecat.pipeline.task import PipelineParams, PipelineTask
from pipecat.processors.audio.vad_processor import VADProcessor
from pipecat.services.deepgram.stt import DeepgramSTTService
from pipecat.services.deepgram.tts import DeepgramTTSService
from pipecat.services.groq.llm import GroqLLMService
from pipecat.transports.smallwebrtc.transport import SmallWebRTCTransport
from pipecat.transports.base_transport import TransportParams

from processors import BeginGameFrame, GameDirector, SpellingCollector


async def run_bot(webrtc_connection) -> None:
    """Build and run the Spell Bee pipeline for a single WebRTC connection."""

    use_llm = os.getenv("USE_LLM_FLAVOR", "true").lower() == "true"
    words_per_session = int(os.getenv("WORDS_PER_SESSION", "10"))

    transport = SmallWebRTCTransport(
        webrtc_connection=webrtc_connection,
        params=TransportParams(
            audio_in_enabled=True,
            audio_out_enabled=True,
        ),
    )

    # Generous endpointing so a kid can pause between letters when spelling.
    # VAD is its own pipeline stage in Pipecat 1.x — it emits
    # VADUserStartedSpeakingFrame / VADUserStoppedSpeakingFrame, which Deepgram
    # STT uses to finalize transcripts and our SpellingCollector uses as the
    # end-of-turn signal.
    vad = VADProcessor(
        vad_analyzer=SileroVADAnalyzer(params=VADParams(stop_secs=1.2, confidence=0.6))
    )

    stt = DeepgramSTTService(
        api_key=os.environ["DEEPGRAM_API_KEY"],
        # Nova-3 handles letter dictation reasonably well; smart_format off so
        # punctuation/casing doesn't muddle single-letter recognition.
        model="nova-3",
        smart_format=False,
        punctuate=False,
    )

    tts = DeepgramTTSService(
        api_key=os.environ["DEEPGRAM_API_KEY"],
        settings=DeepgramTTSService.Settings(voice="aura-2-asteria-en"),
    )

    llm = GroqLLMService(
        api_key=os.environ.get("GROQ_API_KEY", ""),
        settings=GroqLLMService.Settings(model="llama-3.3-70b-versatile"),
    ) if use_llm else None

    spelling_collector = SpellingCollector()
    game_director = GameDirector(
        words_per_session=words_per_session,
        use_llm_flavor=use_llm,
    )

    # Pipeline order:
    #   transport.in → VAD → STT → SpellingCollector → GameDirector
    #     → [LLM] → TTS → transport.out
    # Note: RTVIProcessor/RTVIObserver are added automatically by PipelineTask
    # in Pipecat 1.x — no need to wire them in manually.
    stages: list = [
        transport.input(),
        vad,
        stt,
        spelling_collector,
        game_director,
    ]
    if llm is not None:
        stages.append(llm)
    stages.extend([tts, transport.output()])

    pipeline = Pipeline(stages)

    task = PipelineTask(
        pipeline,
        params=PipelineParams(
            allow_interruptions=True,
            enable_metrics=True,
        ),
    )

    @transport.event_handler("on_client_connected")
    async def _on_connected(transport, client):
        logger.info("Client connected — kicking off the game.")
        # queue_frames injects from outside the pipeline into its head, so the
        # frame propagates through VAD/STT/etc. and reaches GameDirector.
        await task.queue_frames([BeginGameFrame()])

    @transport.event_handler("on_client_disconnected")
    async def _on_disconnected(transport, client):
        logger.info("Client disconnected; cancelling task.")
        await task.cancel()

    runner = PipelineRunner(handle_sigint=False)
    await runner.run(task)
