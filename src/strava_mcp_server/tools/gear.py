from mcp.server.fastmcp import FastMCP
from strava_mcp_server.strava_client import StravaClient

def register(mcp: FastMCP, strava: StravaClient) -> None:
    @mcp.tool()
    async def get_gear_by_id(gear_id: str):
        """
        Get details for a specific piece of gear (bike or shoes) by its ID.
        :param gear_id: The gear ID string (e.g. 'b12345' for bikes, 'g12345' for shoes).
                       The gear_id can be found in activity details under the 'gear_id' field.
        Returns brand, model, name, distance logged, and whether it is the primary gear.
        """
        try:
            g = await strava.get_gear_by_id(gear_id)
            return {
                "id": g.get("id"),
                "name": g.get("name"),
                "nickname": g.get("nickname"),
                "brand_name": g.get("brand_name"),
                "model_name": g.get("model_name"),
                "description": g.get("description") or "",
                "type": g.get("gear_type") or g.get("frame_type"),
                "distance": f"{g.get('distance', 0) / 1000:.0f} km",
                "primary": g.get("primary", False),
                "retired": g.get("retired", False),
            }
        except Exception as e:
            return f"Error fetching gear: {str(e)}"
