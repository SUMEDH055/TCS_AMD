"""
ModernizeIQ MCP Test Client — verifies the MCP server capabilities.

This script starts the MCP server as a subprocess, establishes a stdio connection,
discovers all registered tools and resources, and runs a series of validation tests.
Usage:
    uv run src/mcp_client_test.py
"""

import os
import sys
import asyncio
import logging
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

# Setup logging
logging.basicConfig(level=logging.WARNING, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger("ModernizeIQ-TestClient")

# Get path to mcp_server.py
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER_PATH = os.path.join(ROOT_DIR, "src", "mcp_server.py")

# Server parameters for running it inside our virtual environment
server_params = StdioServerParameters(
    command="uv",
    args=["run", SERVER_PATH],
    env={**os.environ, "CREWAI_TRACING_ENABLED": "false"}
)

async def test_mcp_flow():
    print("=" * 80)
    print("STARTING MODERNIZEIQ MCP SERVER & CLIENT INTEGRATION TEST")
    print("=" * 80)
    
    print("\n[1/5] Connecting to MCP Server over stdio...")
    async with stdio_client(server_params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            print("[OK] Connected. Initializing session...")
            await session.initialize()
            
            # 1. Discover capabilities
            print("\n[2/5] Discovering Server Capabilities:")
            
            # List Tools
            tools_response = await session.list_tools()
            print("\n  Exposed Tools:")
            for tool in tools_response.tools:
                print(f"    - {tool.name:.<35} {tool.description}")
                
            # List Resources
            resources_response = await session.list_resources()
            print("\n  Exposed Resources:")
            for resource in resources_response.resources:
                print(f"    - {str(resource.uri):.<35} {resource.name}")

            # 2. Test tool: list_applications
            print("\n[3/5] Testing Tool: list_applications")
            apps_result = await session.call_tool("list_applications")
            print("  Raw tool text content:")
            for content in apps_result.content:
                # content is typically a TextContent object with a text attribute
                print(f"  {content.text}")

            # 3. Test tool: retrieve_modernization_patterns (RAG)
            print("\n[4/5] Testing Tool: retrieve_modernization_patterns (RAG)")
            query = "Java 7 legacy monolith with security vulnerabilities"
            print(f"  Querying: '{query}'")
            rag_result = await session.call_tool("retrieve_modernization_patterns", {"query": query, "k": 2})
            for content in rag_result.content:
                print(f"  {content.text[:800]}...")

            # 4. Test resource: applications list
            print("\n[5/5] Testing Resource Read: application://app-f91e1d4c")
            app_resource_result = await session.read_resource("application://app-f91e1d4c")
            for content in app_resource_result.contents:
                print("  Resource Data:")
                # Print first 500 characters of app profile
                print(f"  {content.text[:500]}...")

            print("\n" + "=" * 80)
            print("INTEGRATION TEST COMPLETED SUCCESSFULLY!")
            print("=" * 80)

if __name__ == "__main__":
    try:
        asyncio.run(test_mcp_flow())
    except KeyboardInterrupt:
        print("\nTest cancelled by user.")
    except Exception as e:
        print(f"\n[ERROR] Test failed with exception: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
