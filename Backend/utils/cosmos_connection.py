import datetime
import os
from functools import partial

from dotenv import load_dotenv
import uuid
from azure.cosmos import CosmosClient

from utils.log_utils import logger, debug_print
load_dotenv()

import logging

# Suppress verbose Azure Cosmos HTTP logging
logging.getLogger("azure.core.pipeline.policies.http_logging_policy").setLevel(logging.WARNING)
logging.getLogger("azure.core.pipeline").setLevel(logging.WARNING)
logging.getLogger("azure").setLevel(logging.WARNING)

COSMOS_CONNECTION_STRING = os.getenv("COSMOS_CONNECTION_STRING")
COSMOS_DB_NAME = os.getenv("COSMOS_DB_NAME")
COSMOS_CONTAINER_NAME = os.getenv("COSMOS_CONTAINER_NAME")

    # Initialize Cosmos DB client
try:
    cosmos_client = CosmosClient.from_connection_string(COSMOS_CONNECTION_STRING)
    database = cosmos_client.get_database_client(COSMOS_DB_NAME)
    container = database.get_container_client(COSMOS_CONTAINER_NAME)
    cosmos_enabled = True
    logger.info("Cosmos DB connection established successfully")
except Exception as e:
    logger.error(f"Cosmos DB connection failed: {str(e)}")
    cosmos_enabled = False


def save_message_to_cosmos(session_id: str, user_id:str, user_roles:list[str], role: str, content: str, sources: list[dict] | None = None):
    """Save a message to Cosmos DB"""
    if not cosmos_enabled:
        debug_print("Cosmos DB not enabled, skipping message save")
        return
    print("\n=== SAVING MESSAGE TO COSMOS DB ===")
    try:
        # Build the partition key
        user_session_key = f"{user_id}#{session_id}"
        item = {
            "id": str(uuid.uuid4()),
            "session_id": session_id,
            "user_id": user_id,
            "userRoles": user_roles,
            "timestamp": datetime.datetime.utcnow().isoformat(),
            "role": role,
            "content": content,
            "user_session_key": user_session_key,  # ✅ Include partition key
            # ✅ Feedback fields (default)
            "thumbs_up": False,
            "thumbs_down": False
        }
        # ONLY store sources for assistant messages
        if role == "assistant" and sources:
            item["sources"] = sources

        container.create_item(body=item)
        debug_print(f"Message saved to Cosmos DB", {"role": role, "content_length": len(content), "sources_count": len(sources) if sources else 0,})
        return item["id"]
    except Exception as e:
        debug_print(f"Failed to save message to Cosmos DB: {str(e)}")


def get_latest_session_ids(user_id: str, limit: int = 5):
    if not cosmos_enabled:
        debug_print("Cosmos DB not enabled, returning None for session ID")
        return None
    try:
        query = """
        SELECT c.session_id, c.timestamp FROM c
        WHERE c.user_id = @user_id
        ORDER BY c.timestamp DESC
        """
        parameters = [{"name": "@user_id", "value": user_id}]

        items = list(container.query_items(
            query=query,
            parameters=parameters,
            enable_cross_partition_query=True
        ))

        # Deduplicate and limit
        seen = set()
        unique_sessions = []
        for item in items:
            sid = item["session_id"]
            if sid not in seen:
                seen.add(sid)
                unique_sessions.append(sid)
            if len(unique_sessions) >= limit:
                break

        return unique_sessions

    except Exception as e:
        debug_print(f"Failed to retrieve latest session IDs: {str(e)}")
        return None


def get_last_messages_from_cosmos(user_id: str, limit: int = 5):
    """Fetch last N messages per session from Cosmos DB"""
    if not cosmos_enabled:
        debug_print("Cosmos DB not enabled, returning empty context")
        return []

    session_ids = get_latest_session_ids(user_id=user_id, limit=limit)
    if not session_ids:
        debug_print("No session IDs found, returning empty context")
        return []

    messages = []
    for session_id in session_ids:
        try:
            query = f"""
            SELECT c.id, c.role, c.content, c.timestamp FROM c
            WHERE c.user_id = @user_id AND c.session_id = @session_id
        ORDER BY c.timestamp DESC
            """
            parameters = [
                {"name": "@user_id", "value": user_id},
                {"name": "@session_id", "value": session_id}
            ]
            items = list(container.query_items(
                query=query,
                parameters=parameters,
                enable_cross_partition_query=True
            ))

            sorted_items = sorted(items, key=lambda x: x["timestamp"])
            debug_print(f"M Retrieved {len(sorted_items)} messages from Cosmos DB for session {session_id}")

            # Append a dict for each session
            messages.append({
                "session_id": session_id,
                "messages": sorted_items
            })

        except Exception as e:
            debug_print(f"Failed to retrieve messages from Cosmos DB for session {session_id}: {str(e)}")
            continue

    return messages

def get_messages_for_session(user_id: str, session_id: str):
    """
    Fetch all messages for a specific session (ordered)
    """
    if not cosmos_enabled:
        debug_print("Cosmos DB not enabled, returning empty messages")
        return []

    try:
        query = """
        SELECT c.id, c.role, c.content, c.timestamp, c.thumbs_up, c.thumbs_down, c.sources
        FROM c
        WHERE c.user_id = @user_id AND c.session_id = @session_id
        ORDER BY c.timestamp ASC
        """
        parameters = [
            {"name": "@user_id", "value": user_id},
            {"name": "@session_id", "value": session_id},
        ]

        items = list(container.query_items(
            query=query,
            parameters=parameters,
            enable_cross_partition_query=True
        ))

        debug_print(
            f"Retrieved {len(items)} messages for session {session_id}"
        )
        # 🔎 DEBUG: log feedback fields
        for item in items:
            debug_print(
                f"[MSG] id={item.get('id')} "
                f"role={item.get('role')} "
                f"sources={len(item.get('sources', []))} "
                f"thumbs_up={item.get('thumbs_up')} "
                f"thumbs_down={item.get('thumbs_down')}"
            )
        
        # Normalize: always return sources array
        for item in items:
            if "sources" not in item or item["sources"] is None:
                item["sources"] = []

        return items

    except Exception as e:
        debug_print(f"Failed to retrieve session messages: {str(e)}")
        return []

def update_feedback(
    message_id: str,
    session_id: str,
    user_id: str,
    thumbs_up: bool,
    thumbs_down: bool
):
    partition_key = f"{user_id}#{session_id}"

    print("\n=== COSMOS DEBUG ===")
    print("message_id:", message_id)
    print("partition_key:", partition_key)

    try:
        # READ
        message = container.read_item(
            item=message_id,
            partition_key=partition_key
        )
        print("✅ read_item success")

        message["thumbs_up"] = thumbs_up
        message["thumbs_down"] = thumbs_down

        # WRITE
        container.replace_item(
            item=message_id,
            body=message
        )
        print("✅ replace_item success")

        return message

    except Exception as e:
        print("❌ Cosmos error:", str(e))
        raise

def get_last_messages_for_session(user_id: str, session_id: str, limit: int = 5):
    if not cosmos_enabled:
        return []

    query = """
    SELECT c.id, c.role, c.content, c.timestamp
    FROM c
    WHERE c.user_id = @user_id AND c.session_id = @session_id
    ORDER BY c.timestamp DESC
    OFFSET 0 LIMIT @limit
    """

    parameters = [
        {"name": "@user_id", "value": user_id},
        {"name": "@session_id", "value": session_id},
        {"name": "@limit", "value": limit}
    ]

    items = list(container.query_items(
        query=query,
        parameters=parameters,
        enable_cross_partition_query=True
    ))

    # Reverse so oldest → newest for LLM
    return list(reversed(items))

def get_sessions_for_sidebar(user_id: str, limit: int = 5):
    """Fetch session IDs + last message for sidebar display"""
    if not cosmos_enabled:
        return []

    session_ids = get_latest_session_ids(user_id=user_id, limit=limit)
    if not session_ids:
        return []

    sessions = []
    for session_id in session_ids:
        try:
            query = """
            SELECT TOP 1 c.id, c.role, c.content, c.timestamp
            FROM c
            WHERE c.user_id = @user_id AND c.session_id = @session_id
            ORDER BY c.timestamp DESC
            """
            parameters = [
                {"name": "@user_id", "value": user_id},
                {"name": "@session_id", "value": session_id},
            ]
            items = list(container.query_items(
                query=query,
                parameters=parameters,
                enable_cross_partition_query=True
            ))
            last_message = items[0] if items else None
            sessions.append({
                "session_id": session_id,
                "last_message": last_message
            })

        except Exception as e:
            debug_print(f"Failed to get last message for session {session_id}: {e}")
            continue

    return sessions


def delete_session_from_cosmos(user_id: str, session_id: str) -> int:
    """
    Delete all messages for a given session.
    Returns number of deleted items.
    """
    if not cosmos_enabled:
        debug_print("Cosmos DB not enabled, skipping delete")
        return 0

    partition_key = f"{user_id}#{session_id}"
    deleted_count = 0

    try:
        # 1️⃣ Query only IDs inside the partition
        query = """
        SELECT c.id FROM c
        WHERE c.user_id = @user_id AND c.session_id = @session_id
        """
        parameters = [
            {"name": "@user_id", "value": user_id},
            {"name": "@session_id", "value": session_id},
        ]

        items = list(
            container.query_items(
                query=query,
                parameters=parameters,
                partition_key=partition_key  # 🔥 IMPORTANT
            )
        )

        # 2️⃣ Delete each item
        for item in items:
            container.delete_item(
                item=item["id"],
                partition_key=partition_key
            )
            deleted_count += 1

        debug_print(
            f"Deleted session {session_id}",
            {"deleted_messages": deleted_count}
        )

        return deleted_count

    except Exception as e:
        logger.error(f"Failed to delete session {session_id}: {str(e)}")
        raise
