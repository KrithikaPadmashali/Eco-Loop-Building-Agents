import asyncio
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():

    # Tell the MCP client how to start our MCP server.
    server_params = StdioServerParameters(
        command=sys.executable,
        args=["mcp_server.py"],
    )

    print("Starting MCP server through client...")

    async with stdio_client(server_params) as (read, write):

        async with ClientSession(read, write) as session:

            # MCP handshake
            await session.initialize()

            print("\nMCP CONNECTION SUCCESSFUL")

            # Ask the server which tools it exposes.
            tools_response = await session.list_tools()

            print("\n========== AVAILABLE MCP TOOLS ==========\n")

            for tool in tools_response.tools:
                print(f"- {tool.name}")

            print("\n=========================================")

            # First test a read-only tool.
            print("\nCalling run_simulation()...")

            result = await session.call_tool(
                "run_simulation",
                arguments={}
            )

            print("\n========== SIMULATION RESULT ==========\n")

            for content in result.content:
                if hasattr(content, "text"):
                    print(content.text)
                else:
                    print(content)

            print("\n=======================================")


            # Now ask for the state created by that simulation
            print("\nCalling get_simulation_state()...")

            state = await session.call_tool(
                "get_simulation_state",
                arguments={}
            )

            print("\n========== CURRENT STATE ==========\n")

            for content in state.content:
                if hasattr(content, "text"):
                    print(content.text)
                else:
                    print(content)

            print("\n===================================")

            print("\n========== TOOL RESULT ==========\n")

            for content in result.content:
                if hasattr(content, "text"):
                    print(content.text)
                else:
                    print(content)

            print("\n=================================")


if __name__ == "__main__":
    asyncio.run(main())