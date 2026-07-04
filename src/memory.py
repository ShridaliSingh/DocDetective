history = []  #list of dictionaries
feedback = [] #list

def add_feedback(fb):
    feedback.append(fb)

def get_feedback():
    return feedback

def add_history(user_ques, response):
    turn = {}
    turn["ques"] = user_ques
    turn["response"] = response
    history.append(turn)

def get_history():
    return history
