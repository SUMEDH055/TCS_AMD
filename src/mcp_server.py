"""
ModernizeIQ MCP Server — exposes application modernization analysis and RAG capabilities.

Exposes tools and resources to any MCP client (such as Claude Desktop or Cursor).
To run this server:
    uv run src/mcp_server.py
"""

import os
import sys
import json
import logging
from typing import List, Dict, Any, Optional

# Add the project root to sys.path so we can import config, crew, rag, etc.
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.append(ROOT_DIR)

# pyrefly: ignore [missing-import]
from config import DATA_PATH, KNOWLEDGE_BASE_DIR
from mcp.server.fastmcp import FastMCP

# Setup basic logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("ModernizeIQ-MCP")

# Initialize FastMCP Server
mcp = FastMCP("ModernizeIQ")

# Paths
APPS_FILE = os.path.join(ROOT_DIR, DATA_PATH)
RESULTS_FILE = os.path.join(ROOT_DIR, "data", "results.json")
KB_DIR = os.path.join(ROOT_DIR, KNOWLEDGE_BASE_DIR)


def _load_apps() -> List[Dict[str, Any]]:
    """Helper to load synthetic apps from JSON database."""
    if not os.path.exists(APPS_FILE):
        logger.error(f"Applications file not found at {APPS_FILE}")
        return []
    with open(APPS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


# =============================================================================
# RESOURCES
# =============================================================================

@mcp.resource("portfolio://results")
def get_portfolio_results() -> str:
    """Get the precomputed portfolio analysis results (dashboard data)."""
    if not os.path.exists(RESULTS_FILE):
        return json.dumps({"error": "No results available yet. Run the batch portfolio analysis tool first."}, indent=2)
    with open(RESULTS_FILE, "r", encoding="utf-8") as f:
        return f.read()


@mcp.resource("applications://list")
def get_all_applications_resource() -> str:
    """Get the complete raw JSON representation of all application profiles."""
    apps = _load_apps()
    return json.dumps(apps, indent=2)


@mcp.resource("application://{app_id}")
def get_application_resource(app_id: str) -> str:
    """Get the raw JSON representation of a specific application by its ID (e.g. app-f91e1d4c)."""
    apps = _load_apps()
    app = next((a for a in apps if a["id"] == app_id or a["name"] == app_id), None)
    if not app:
        return json.dumps({"error": f"Application {app_id} not found."}, indent=2)
    return json.dumps(app, indent=2)


@mcp.resource("pattern://{filename}")
def get_pattern_resource(filename: str) -> str:
    """Get the markdown contents of a specific pattern document (e.g. retire_pattern.md)."""
    # Sanitize filename to prevent directory traversal
    safe_name = os.path.basename(filename)
    path = os.path.join(KB_DIR, safe_name)
    if not os.path.exists(path):
        # try adding extension
        if not safe_name.endswith(".md"):
            path = os.path.join(KB_DIR, safe_name + ".md")
            
    if not os.path.exists(path):
        return f"Error: Pattern document '{filename}' not found."
        
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


# =============================================================================
# TOOLS
# =============================================================================

@mcp.tool()
def list_applications() -> List[Dict[str, Any]]:
    """
    List all applications in the enterprise portfolio with basic metadata.
    
    Returns:
        A list of application profiles including id, name, archetype, language, criticality, and expected 6R decision.
    """
    apps = _load_apps()
    summary = []
    for app in apps:
        summary.append({
            "id": app.get("id"),
            "name": app.get("name"),
            "archetype": app.get("archetype"),
            "language": app.get("language"),
            "criticality": app.get("criticality"),
            "expected_6r": app.get("expected_6r")
        })
    return summary


@mcp.tool()
def get_application_details(app_id: str) -> Dict[str, Any]:
    """
    Get the complete operational, security, and infrastructure details of a specific application.
    
    Args:
        app_id: The ID of the application (e.g. 'app-f91e1d4c') or name.
    """
    apps = _load_apps()
    app = next((a for a in apps if a["id"] == app_id or a["name"] == app_id), None)
    if not app:
        raise ValueError(f"Application ID '{app_id}' not found in database.")
    return app


@mcp.tool()
def retrieve_modernization_patterns(query: str, k: int = 3) -> List[Dict[str, str]]:
    """
    Query the knowledge base (ChromaDB RAG) for relevant modernization patterns, indicators, and anti-patterns.
    
    Args:
        query: The search query (e.g. 'replatforming COBOL mainframe applications').
        k: The number of top documents to retrieve (default is 3).
    """
    # Import here to avoid loading heavy sentence-transformers on startup
    from rag import retrieve_patterns
    
    logger.info(f"Retrieving top-{k} patterns for query: '{query}'")
    results = retrieve_patterns(query, k=k)
    
    formatted = []
    for source, doc in results:
        formatted.append({
            "source": source,
            "pattern_details": doc
        })
    return formatted


@mcp.tool()
def analyze_application(app_id: str) -> Dict[str, Any]:
    """
    Run the 3-agent CrewAI pipeline live on a single application. 
    It will score risk, pick a 6R decision, ground it in RAG patterns, and generate an executive explanation.
    
    Args:
        app_id: The ID of the application to analyze (e.g. 'app-f91e1d4c') or name.
    """
    # Import here so that LLM dependencies are deferred until execution
    # pyrefly: ignore [missing-import]
    from crew import analyze_app
    
    apps = _load_apps()
    app = next((a for a in apps if a["id"] == app_id or a["name"] == app_id), None)
    if not app:
        raise ValueError(f"Application ID '{app_id}' not found in database.")
        
    logger.info(f"Starting multi-agent analysis for application: {app['name']}")
    result = analyze_app(app)
    logger.info(f"Completed analysis for {app['name']}. Decision: {result['decision']}")
    return result


@mcp.tool()
def run_batch_portfolio_analysis() -> Dict[str, Any]:
    """
    Run the batch modernization pipeline on ALL applications in the portfolio and save to results.json.
    This executes the complete portfolio scorecard generation.
    """
    from run_all import main as batch_main
    
    logger.info("Executing batch portfolio modernization pipeline...")
    batch_main()
    
    # Read and return the generated metadata summary
    if os.path.exists(RESULTS_FILE):
        with open(RESULTS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return {
                "status": "success",
                "summary": data.get("meta"),
                "results_file_path": RESULTS_FILE
            }
    return {"status": "error", "message": "Results file could not be generated."}


if __name__ == "__main__":
    # Start the FastMCP stdio server
    logger.info("Starting ModernizeIQ FastMCP Server...")
    mcp.run(transport="stdio")
