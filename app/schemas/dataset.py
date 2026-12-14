from pydantic import BaseModel, Field


class WaxsInspectRequest(BaseModel):
    data_dir: str = Field(..., description="Directory containing Sample_N.dat profiles")
    metadata_file: str = Field(..., description="Path to Data_supplement_file.xlsx")
