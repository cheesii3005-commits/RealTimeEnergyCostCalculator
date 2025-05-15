# DTO for system calculation
from pydantic import BaseModel

# TODO: Only fields needed for system logic

class UserDTO(BaseModel):
    name: str
    email: str
    

class RegionDTO(BaseModel):
    region_name: str
    loss_factor: float
    
    