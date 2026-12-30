import os
from pipeline import AnswerUnavailable, process_document, process_question
from speak import speak
from memory import add_feedback, add_history
from memory import get_history, get_feedback
import pygame # type: ignore

def main():
    inpt = input("Input file path(s) to be investigated (pptx/pdf/txt/docx) separated by space : ").strip()
    path = inpt.split() #list of file paths

    path_correct = []

    for p in path:
        if os.path.exists(p):
            _ , ext = os.path.splitext(p)
            if ext in ['.pptx', '.docx', '.txt', '.pdf']:
                if p not in path_correct:
                    path_correct.append(p)
            
    if len(path_correct) != len(path):
        print("Unsupported/Repeacted files are ignored.")

    if len(path_correct) > 0:
        faiss_indices, chunks_list = process_document(path_correct)
    else :
        print("All files paths not supported or incorrect")
        return

    print("""Ask away your queries!!
    Enter 'DONE' when you want this session to end.""")
    
    try :
        while True:
            user_ques = input("Question :").strip()
            if user_ques.lower() == "done" :
                if pygame.mixer.music.get_busy():
                    pygame.mixer.music.stop()
                print()
                print("Session ended.")
                return 
            
            his = get_history() #list of dics
            history = []
            for h in his:
                q = h["ques"] #ques str
                r = h["response"] #response str
                l = q + "  :  " + r
                history.append(l)

            try:
                llm_ans = process_question(user_ques, faiss_indices, chunks_list, history, get_feedback())
            except AnswerUnavailable:
                print("The AI service is busy. Please try again in a minute.")
                continue
            print(f"Response : {llm_ans}")

            spk = input("Do you want to read aloud the last response? (y/n) : ").lower()
            if spk == "y" :
                speak(llm_ans)
            else :
                if pygame.mixer.music.get_busy():
                    pygame.mixer.music.stop()

            add_history(user_ques, llm_ans)

            feedback = input("How was the response? (good/bad) : ").strip()
            if feedback == "bad":
                fb = input("Please tell what went wrong : ")
                add_feedback(fb)
    except KeyboardInterrupt:
        if pygame.mixer.music.get_busy():
            pygame.mixer.music.stop()
        print()
        print("Session ended.")
        return
        
if __name__ == "__main__":
    main()
