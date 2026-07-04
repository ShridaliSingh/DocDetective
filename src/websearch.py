from tavily import TavilyClient
from dotenv import load_dotenv
import os

load_dotenv()
tavily_client = TavilyClient(api_key = os.getenv("TAVILY_API_KEY"))

def webresult(ques_str) -> str:
    response = tavily_client.search(ques_str)
    result = ""

    for r in response["results"]:
        result += "\n" + r["content"]
    # returns a string of web response
    return result
