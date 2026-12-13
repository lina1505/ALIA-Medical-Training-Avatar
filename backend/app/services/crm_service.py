from app.db.supabase_client import supabase
def get_all_sessions():
    result = supabase.table("sessions")\
        .select("*")\
        .order("started_at", desc=True)\
        .execute()
    return result.data

def get_all_scores():
    result = supabase.table("score")\
        .select("*")\
        .execute()
    return result.data

def get_dialogues(session_id: str):
    result = supabase.table("dialogues")\
        .select("*")\
        .eq("session_id", session_id)\
        .order("turn_number")\
        .execute()
    return result.data