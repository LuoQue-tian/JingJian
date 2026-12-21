import asyncio,sys,json
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
async def main():
    async with stdio_client(StdioServerParameters(command=sys.argv[1] if len(sys.argv)>1 else sys.executable,args=[] if len(sys.argv)>1 else ['-B','-m','pipeline.resolve_mcp'])) as (r,w):
        async with ClientSession(r,w) as c:
            s=await c.initialize()
            print(s.serverInfo,s.protocolVersion)
            print([t.name for t in (await c.list_tools()).tools])
            prompts=await c.list_prompts()
            for p in prompts.prompts:assert (await c.get_prompt(p.name)).messages
            print([p.name for p in prompts.prompts])
            a=await c.call_tool('inspect_example',{})
            print(json.loads(a.content[0].text)['audit'])
            for name,args in [('run_lua',{}),('focus_shot',{'shot':0,'anchor':'end'})]:
                assert (await c.call_tool(name,args)).isError
            print("invalid operations rejected")
asyncio.run(main())
