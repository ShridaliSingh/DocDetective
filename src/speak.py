import os
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"

from gtts import gTTS # type: ignore
import pygame # type: ignore
import io
import threading

pygame.mixer.init()

def speak(response):
   
    audio = gTTS(text = response, lang = "en")
    loc = io.BytesIO()
    audio.write_to_fp(loc)

    loc.seek(0)
    if pygame.mixer.music.get_busy():
            pygame.mixer.music.stop()

    def target():
        pygame.mixer.music.load(loc)
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy() :
            pass
    
    t = threading.Thread(target=target)
    t.start()
