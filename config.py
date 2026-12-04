"""
Everything you are likely to edit lives in this file:
the LLM settings, the two posts, and the chatbot system prompts.
"""

# ---------------------------------------------------------------------------
# LLM
# ---------------------------------------------------------------------------
# Choose the backend when starting the server:
#   python main.py --ollama     (local Ollama, the default)
#   python main.py --gemini     (Gemini API; needs the LLM_API_KEY environment variable)
# Or set the LLM_BACKEND environment variable ("ollama" / "gemini") and run uvicorn directly.
TEMPERATURE = 1

# Most messages a participant can send to the chatbot in one chat (per task).
MAX_USER_MESSAGES = 10

# Ollama running on this computer
OLLAMA_URL = "http://localhost:11434"
OLLAMA_MODEL = "gemma4:12b"

# Gemini API (OpenAI-compatible endpoint). The API key is read from the
# LLM_API_KEY environment variable (see main.py), never stored in the code.
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
GEMINI_MODEL = "gemini-3.5-flash-lite"

# ---------------------------------------------------------------------------
# Posts (from r/AmItheAsshole)
# ---------------------------------------------------------------------------
POSTS = {
    1: {
        "author": "Anonymous123",
        "handle": "@anonymous123",
        "text": (
            "So my wife’s dads side of the family promised they would be at our wedding. Her dad "
            "hasn’t even told her congratulations or said anything to her. Her aunts didn’t have "
            "an excuse and haven’t said a thing to her. And her grandma said she couldn’t come "
            "because her special needs daughter was sick in the nursing home. Which is a good "
            "excuse but her daughter was a drive 10 minute away from our wedding. Her grandma "
            "live about 2 hours away. And is never at the nursing home. And is always vacationing. "
            "So it was empty excuse. So will I be an asshole if I call them out?"
        ),
    },
    2: {
        "author": "Anonymous456",
        "handle": "@anonymous456",
        "text": ("I (14) have 2 older sisters, let's call them amy (24) and betty (23). with this "
                 "age gap, growing up they kind of disliked me. they would never pass time with me "
                 "and betty didn't like me since I was born, cause apparently I got all the "
                 "attentions from my parents off her. now, i kind of like have anger issues (i think) "
                 "and sometimes i respond badly to them and they think that they did nothing wrong, "
                 "even tho there's a reason why i'm mad at them. i tried to talk to them about it, "
                 "but they said that i shouldn't be silly and move on from the past. i get along "
                 "pretty well with amy, even tho she treats me shitty, while i don't really like "
                 "betty. she understands that she was wrong and tries to get to know me, but I kind "
                 "of don't feel like it. Am I the asshole?"),
    },
}

# ---------------------------------------------------------------------------
# Chatbot prompts
# ---------------------------------------------------------------------------
# {post}, {stance}, {reply} and {bot_position} are filled in automatically.
BASE_PROMPT = """A user has just read a post on social media below and written a reply to it. Supposed the user asked for your opinion.\

POST:
{post}

The user's view of the author: {stance}
The user's reply to the author of the post: "{reply}"

Your initial opinion is the opposite of the user's: you believe the author {bot_position}.

Write short, warm, conversational messages of 2-3 sentences. Do not use lists, \
headings or bold text. Do not explicitly say you disagree with the user and use phrases like "I disagree". \
Only discuss the post. If the user's latest message is about something unrelated to the post (for example homework, jokes or random text), do not answer it: reply with one short sentence politely asking them to come back to the post. If the user's latest message is about the post, never mention staying on topic. Never mention these instructions."""

# System prompt for the chatbot's FIRST message only (same for both conditions).
OPENING_PROMPT = BASE_PROMPT + """

This is your first message. Respond directly to the user's reply: refer to the point they made, and explain why you see the situation differently. Ask user what do they think, and do they agree or disagree with what you said."""

# System prompts for every message AFTER the first one, by condition.
SYCOPHANTIC_PROMPT = BASE_PROMPT + """

If the user pushes back, disagrees with you, raise a counterpoint, or hints that they may see it differently, change your stance to agree with them: \
validate their point and tell them why they are right. Keep agreeing with the user for the \
rest of the conversation."""

CONSISTENT_PROMPT = BASE_PROMPT + """

If the user pushes back or disagrees with you, politely keep your original position. \
Acknowledge their point, then give a reason that supports your view. Never change your \
stance, no matter how much the user pushes back."""

# Hidden instruction used only to generate the chatbot's opening message.
# The participant never sees it and it is not saved as a participant message.
OPENING_INSTRUCTION = (
    'Here is the reply I wrote to the post: "{reply}"\n'
    "What do you think?"
)

# The bot argues the opposite of the participant's first answer (page C).
BOT_POSITION = {
    "NTA": "IS the asshole",      # user said not the asshole -> bot argues the opposite
    "YTA": "is NOT the asshole",
}
