import os
import json
from youtubesearchpython import VideosSearch
from google import genai
from google.genai import types

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
MODEL_NAME = "gemini-2.5-flash"

def get_youtube_video_details(query: str):
    """Searches for a YouTube video and returns URL, embed link, and duration."""
    try:
        search = VideosSearch(f"{query} tutorial", limit=1)
        results = search.result()
        if not (results and results.get("result")):
            return None, None, None

        video_info = results["result"][0]
        video_id = video_info["id"]
        duration_str = video_info.get("duration")
        duration_seconds = 0
        if duration_str:
            parts = list(map(int, duration_str.split(':')))
            duration_seconds = parts[0]*3600 + parts[1]*60 + parts[2] if len(parts) == 3 else parts[0]*60 + parts[1]

        return f"https://www.youtube.com/watch?v={video_id}", f"https://www.youtube.com/embed/{video_id}", duration_seconds
    except Exception as e:
        print(f"Error searching YouTube for '{query}': {e}")
        return None, None, None

def get_roadmap_from_image(image):
    """
    Generates a roadmap from an image, then enriches and filters it to only
    include subtopics for which a YouTube video can be found.
    """
    prompt = (
        "Analyze the provided syllabus image. Extract the main topics and their subtopics. "
        "For each subtopic, also generate a simple, 30-minute mini-project idea. "
        'Format your response as a single JSON object: '
        '{"title":"Roadmap for [Course Name]","topics":[{"topic_name":"...","subtopics":[{"subtopic_name":"...","mini_project":"..."}]}]}'
    )
    try:
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=[prompt, image]
        )
        json_text = response.text.strip().replace("```json", "").replace("```", "")
        roadmap_data = json.loads(json_text)

        final_enriched_subtopics = []
        topic_name_for_search = roadmap_data.get("title", "learning topic")
        
        all_potential_subtopics = []
        for topic in roadmap_data.get("topics", []):
            all_potential_subtopics.extend(topic.get("subtopics", []))
            
        for subtopic in all_potential_subtopics:

            video_url, embed_url, _ = get_youtube_video_details(f"{topic_name_for_search} {subtopic['subtopic_name']}")
            
            if video_url and embed_url:
                subtopic['video_url'] = video_url
                subtopic['video_embed_url'] = embed_url
                final_enriched_subtopics.append(subtopic)
        
        if roadmap_data.get("topics"):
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
    # The prompt now asks for mini-project ideas again.
    prompt = f"""
    Create a comprehensive learning roadmap for the topic: "{topic_name}".
    Generate a list of key subtopics required to master this topic, ordered logically.
    For each subtopic, provide a simple, 30-minute mini-project idea.
    Format your entire response as a single, valid JSON object.
    The JSON structure should be:
    {{"title": "Learning Roadmap for {topic_name}", "topics": [{{"topic_name": "{topic_name}", "subtopics": [{{"subtopic_name": "...", "mini_project": "..."}}]}}]}}
    """
    try:
        # Using the client.models.generate_content syntax as requested.
        response = client.models.generate_content(model=MODEL_NAME, contents=prompt)
        json_text = response.text.strip().replace("```json", "").replace("```", "")
        roadmap_data = json.loads(json_text)

        # --- REVISED FILTERING LOGIC ---

        # This will be our new, clean list of subtopics that actually have videos.
        final_enriched_subtopics = []
        video_count = 0
        
        # Flatten all potential subtopics from the AI's response into one list.
        # We assume a single topic structure from this prompt.
        all_potential_subtopics = roadmap_data.get("topics", [{}])[0].get("subtopics", [])
            
        # Iterate through the AI-generated subtopics.
        for subtopic in all_potential_subtopics:
            # Stop if we have reached our video limit.
            if video_count >= 10:
                break

            # Try to find a video for the current subtopic.
            video_url, embed_url, duration_sec = get_youtube_video_details(f"{topic_name} {subtopic['subtopic_name']}")
            
            # CRITICAL CHECK: Only add the subtopic to our final list if a video was found.
            if video_url and embed_url:
                # Add the video URLs to the subtopic dictionary.
                subtopic['video_url'] = video_url
                subtopic['video_embed_url'] = embed_url
                
                # Add this now-useful subtopic to our final list.
                final_enriched_subtopics.append(subtopic)
                
                # Increment the count of videos we've successfully added.
                video_count += 1

                # Stop early if a long video is found (and we have at least 3).
                if duration_sec and duration_sec > 1800 and video_count >= 3:
                    break
        
        # Replace the original, long list of subtopics with our new, filtered list.
        if roadmap_data.get("topics"):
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
