import os
import json
from youtube_search import YoutubeSearch  # <-- Replaced the YouTube search library
from google import genai
from google.genai import types

# --- START OF MODIFICATIONS ---

# Ensure Gemini API key is loaded and raise an error if not found
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    raise ValueError("GEMINI_API_KEY environment variable not found. Please create a .env file.")

client = genai.Client(api_key=GEMINI_API_KEY)

# Use valid, current model names
MODEL_NAME = "gemini-1.5-flash"
LITE_MODEL = "gemini-1.5-flash"

def parse_hms_duration(duration_str: str) -> int:
    """Parses a H:M:S or M:S duration string and returns total seconds."""
    if not duration_str:
        return 0
    parts = list(map(int, duration_str.split(':')))
    seconds = 0
    try:
        if len(parts) == 3:  # HH:MM:SS
            seconds = parts[0] * 3600 + parts[1] * 60 + parts[2]
        elif len(parts) == 2:  # MM:SS
            seconds = parts[0] * 60 + parts[1]
        elif len(parts) == 1: # SS
            seconds = parts[0]
    except (ValueError, IndexError):
        return 0
    return seconds

def get_youtube_video_details(query: str):
    """Searches YouTube using youtube-search and returns URL, embed link, and duration string."""
    try:
        results = YoutubeSearch(f"{query} tutorial", max_results=1).to_dict()
        if not results:
            return None, None, None
        
        video_data = results[0]
        video_id = video_data['id']
        duration = video_data.get('duration')

        return (
            f"https://www.youtube.com/watch?v={video_id}",
            f"https://www.youtube.com/embed/{video_id}",
            duration
        )
    except Exception as e:
        print(f"Error searching YouTube with youtube-search for '{query}': {e}")
        return None, None, None


def get_youtube_video_details_for_image(query: str):
    """Searches YouTube using youtube-search and returns only URL + embed."""
    try:
        results = YoutubeSearch(f"{query} tutorial", max_results=1).to_dict()
        if not results:
            return None, None

        video_data = results[0]
        video_id = video_data['id']

        return (
            f"https://www.youtube.com/watch?v={video_id}",
            f"https://www.youtube.com/embed/{video_id}",
        )
    except Exception as e:
        print(f"Error searching YouTube with youtube-search for '{query}': {e}")
        return None, None

# --- END OF MODIFICATIONS ---


def get_roadmap_from_image(image):
    """
    Generates a roadmap from an image, then enriches and filters it to only
    include subtopics for which a YouTube video can be found.
    """
    prompt = (
        "Analyze the provided syllabus image. Extract the main topics and their subtopics in logical learning order. "
        "For each subtopic, also generate a simple, 30-minute mini-project idea. "
        'Format your response as a single JSON object: '
        '{"title":"Roadmap for [Course Name]","topics":[{"topic_name":"...","subtopics":[{"subtopic_name":"...","mini_project":"..."}]}]}'
    )
    try:
        response = client.models.generate_content(
            model=LITE_MODEL,
            contents=[prompt, image]
        )
        json_text = response.text.strip().replace("```json", "").replace("```", "")
        roadmap_data = json.loads(json_text)

        final_enriched_subtopics = []
        topic_name_for_search = roadmap_data.get("title", "learning topic")
        
        all_potential_subtopics = []
        for topic in roadmap_data.get("topics", []):
            all_potential_subtopics.extend(topic.get("subtopics", []))
            
        # Limit the number of subtopics to process to prevent too many API calls and long load times.
        SUBTOPIC_LIMIT = 100
        limited_subtopics = all_potential_subtopics[:SUBTOPIC_LIMIT]
        
        # Now, only loop through the limited list.
        for subtopic in limited_subtopics:
            video_url, embed_url = get_youtube_video_details_for_image(f"{topic_name_for_search} {subtopic['subtopic_name']}")
            
            if video_url and embed_url:
                subtopic['video_url'] = video_url
                subtopic['video_embed_url'] = embed_url
                final_enriched_subtopics.append(subtopic)
        
        # Add a safety check to ensure the 'topics' list exists and is not empty
        if roadmap_data.get("topics") and roadmap_data["topics"]:
            roadmap_data["topics"][0]["subtopics"] = final_enriched_subtopics
        
        return roadmap_data

    except Exception as e:
        print(f"Error processing image with Gemini: {e}")
        return {"error": "Failed to parse syllabus from image."}

def get_roadmap_from_topic(topic_name: str):
    """
    Generates a topic-based roadmap with mini-projects, then enriches and filters
    it to only include subtopics for which a YouTube video can be found.
    """
    prompt = f"""
    Create a comprehensive learning roadmap for the topic: "{topic_name}".
    Generate a list of key subtopics required to master this topic, ordered logically.
    For each subtopic, provide a simple, 30-minute mini-project idea.
    Format your entire response as a single, valid JSON object.
    The JSON structure should be:
    {{"title": "Learning Roadmap for {topic_name}", "topics": [{{"topic_name": "{topic_name}", "subtopics": [{{"subtopic_name": "...", "mini_project": "..."}}]}}]}}
    """
    try:
        response = client.models.generate_content(model=MODEL_NAME, contents=prompt)
        json_text = response.text.strip().replace("```json", "").replace("```", "")
        roadmap_data = json.loads(json_text)

        final_enriched_subtopics = []
        video_count = 0
        
        all_potential_subtopics = roadmap_data.get("topics", [{}])[0].get("subtopics", [])
            
        for subtopic in all_potential_subtopics:
            if video_count >= 10:
                break
            
            # Use the new function which returns duration as "M:SS"
            video_url, embed_url, duration_str = get_youtube_video_details(f"{topic_name} {subtopic['subtopic_name']}")
            
            if video_url and embed_url:
                subtopic['video_url'] = video_url
                subtopic['video_embed_url'] = embed_url
                
                final_enriched_subtopics.append(subtopic)
                video_count += 1

                # Parse the new duration format and check against 30 mins (1800s)
                duration_sec = parse_hms_duration(duration_str)
                if duration_sec > 1800 and video_count >= 3:
                    break
        
        if roadmap_data.get("topics") and roadmap_data["topics"]:
            roadmap_data["topics"][0]["subtopics"] = final_enriched_subtopics
        
        return roadmap_data

    except Exception as e:
        print(f"Error generating roadmap from topic: {e}")
        return {"error": "Failed to generate roadmap from the topic."}

def generate_checklist_from_video(video_url: str):
    """Generates a checklist from a YouTube video URL using Gemini API correctly."""
    prompt = (
        "Analyze this video's content. Based on the key concepts explained, "
        "create a concise, actionable to-do list for a learner. "
        "The list should contain between 3 to 5 steps. "
        "Format as a single JSON array of strings. "
        'Example: ["Understand concept X", "Practice Y", "Review Z"]'
    )
    try:
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=types.Content(parts=[
                types.Part(file_data=types.FileData(file_uri=video_url)),
                types.Part(text=prompt)
            ])
        )
        json_text = response.text.strip().replace("```json", "").replace("```", "").strip()
        checklist = json.loads(json_text)
        if not isinstance(checklist, list):
            raise ValueError("Model did not return a JSON list")
        return checklist
    except Exception as e:
        print(f"Error generating checklist from video '{video_url}': {e}")
        print("Raw response:", getattr(e, 'response', None))
        return [
            "Could not process video, please watch manually.",
            "Take notes on key concepts.",
            "Try to replicate the project shown."
        ]