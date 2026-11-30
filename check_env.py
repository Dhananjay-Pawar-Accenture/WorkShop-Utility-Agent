import os, sys, shutil
import anthropic, a2a, fastapi, uvicorn, faster_whisper
import docx, pptx, openpyxl, pypdf, jwt, claude_agent_sdk, pytest
import workshop_agent

print("Python:", sys.version.split()[0])
print("ffmpeg:", shutil.which("ffmpeg"))
print("API key set (optional if signed in to Claude):", bool(os.getenv("ANTHROPIC_API_KEY")))
print("Package import OK:", workshop_agent.__name__)
print("All imports OK")