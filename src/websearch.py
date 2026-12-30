import os
from functools import lru_cache

from dotenv import load_dotenv
from tavily import TavilyClient

load_dotenv()


@lru_cache(maxsize=1)
def client():
    return TavilyClient(api_key=os.getenv("TAVILY_API_KEY"))


def webresult(ques_str) -> str:
    response = client().search(ques_str)
    return "\n".join(f"{r['url']}\n{r['content']}\n" for r in response["results"])
