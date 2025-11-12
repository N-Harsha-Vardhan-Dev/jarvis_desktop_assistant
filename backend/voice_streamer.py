import asyncio
import edge_tts

async def stream_tts(text_chunks):
    communicator = edge_tts.Communicate(rate="+5%")

    async for chunk in text_chunks:
        # Speak each partial chunk (non-blocking)
        try:
            await communicator.stream(chunk)
        except Exception:
            continue
