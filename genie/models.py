"""Public types shared by the Commerce API, FastMCP, and Genie."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
Sort = Literal["rating", "price", "eta", "light"]
Tag = Literal["egg", "dairy", "peanut", "tree_nut", "soy", "gluten", "shellfish"]
City = Literal["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"]
Action = Literal["add", "set", "remove", "replace", "clear", "constrain"]
Status = Literal[
    "PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"
]
Q = Annotated[int, Field(ge=1, le=50, strict=True)]
Amount = Annotated[int, Field(ge=1, le=100000)]
Spice = Annotated[int, Field(ge=0, le=5)]
Limit = Annotated[int, Field(ge=1, le=100)]
Rating = Annotated[float, Field(ge=0, le=5)]
Short = Annotated[str, Field(max_length=100)]
CITIES = list(City.__args__)
TAGS = list(Tag.__args__)
ALIASES = {
    "peanuts": "peanut",
    "nuts": "nuts",
    "tree nuts": "tree_nut",
    "tree nut": "tree_nut",
    "tree_nuts": "tree_nut",
    "milk": "dairy",
    "eggs": "egg",
    "soya": "soy",
    "wheat": "gluten",
    "prawns": "shellfish",
    "cashews": "tree_nut",
    "almonds": "tree_nut",
    "tree-nuts": "tree_nut",
    "tree-nut": "tree_nut",
    "lactose": "dairy",
    "shrimp": "shellfish",
    "prawn": "shellfish",
    "soybean": "soy",
    "cashew": "tree_nut",
    "almond": "tree_nut",
    "nut": "nuts",
    "groundnut": "peanut",
    "groundnuts": "peanut",
}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Restrictions(Strict):
    diet: Diet | None = None
    allergens: list[Tag] = Field(default_factory=list)
    budget: Amount | None = None
    max_eta: Annotated[int, Field(ge=1, le=1440)] | None = None

    @field_validator("allergens", mode="before")
    @classmethod
    def tags(cls, v):
        if not isinstance(v, list):
            raise ValueError("Use a list of allergens")
        out = set()
        for t in v:
            if not isinstance(t, str):
                raise ValueError("Unknown allergen")
            t = t.lower().strip()
            t = ALIASES.get(t, t)
            if t == "nuts":
                out.update(["peanut", "tree_nut"])
            else:
                out.add(t)
        return sorted(out)

    @field_validator("diet", mode="before")
    @classmethod
    def diets(cls, v):
        if not isinstance(v, str):
            return v
        t = v.lower().replace("-", "").replace(" ", "")
        return {
            "vegetarian": "veg",
            "nonvegetarian": "nonveg",
            "egg": "eggetarian",
        }.get(t, t)


class Profile(Restrictions):
    city: City = "Hyderabad"
    diet: Diet = "veg"
    budget: Amount = 500
    address: str = Field(default="", max_length=180)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)

    @field_validator("city", mode="before")
    @classmethod
    def city_name(cls, v):
        if not isinstance(v, str):
            return v
        name = v.strip().title()
        return {"Bangalore": "Bengaluru", "New Delhi": "Delhi"}.get(name, name)

    @model_validator(mode="after")
    def coords(self):
        if (self.lat is None) != (self.lng is None):
            raise ValueError("Provide both latitude and longitude, or neither.")
        if not self.address:
            self.address = f"{self.city} city centre (demo)"
        return self


class Search(Restrictions):
    query: Short = ""
    cuisine: Short = ""
    restaurant_name: Short = ""
    restaurant_id: Short = ""
    dish_id: Short = ""
    city: Short = ""
    veg_only: bool = False
    nonveg_only: bool = False
    min_price: int = Field(ge=0, default=0)
    max_price: Amount | None = None
    min_rating: Rating = 0
    min_spice: Spice = 0
    max_spice: Spice = 5
    limit: Limit = 20
    sort_by: Sort = "rating"
    quantity: Q = 1


class QueryFilters(Search):
    # HTTP query values arrive as strings, JSON cart quantities remain strict.
    quantity: int = Field(default=1, ge=1, le=50)


class Serving(Strict):
    dish_id: Short
    quantity: Q = 1


class Change(Restrictions):
    additional_items: list[Serving] = Field(default_factory=list, max_length=24)
    dish_id: Short = ""
    quantity: Q = 1
    action: Action = "add"
    replace_dish_id: Short = ""
    expected_version: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_action(self):
        if self.additional_items and self.action != "add":
            raise ValueError("Only an addition can include more servings.")
        if self.action == "constrain" and not (
            self.budget or self.diet or self.max_eta or self.allergens
        ):
            raise ValueError("Supply a restriction.")
        return self


class Dish(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: Spice
    allergens: list[Tag]
    price: int
    prep_minutes: int
    rating: float
    eta_minutes: int
    restaurant_name: str
    cuisine: str
    distance_km: float


class Restaurant(BaseModel):
    id: str
    name: str
    cuisine: str
    rating: float
    city: str
    is_open: bool
    open_hours: str
    price_band: int
    distance_km: float
    matching_dishes: list[Dish]
    eta_minutes: int | None = None


class Line(Dish):
    quantity: int
    line_total: int


class Cart(BaseModel):
    items: list[Line]
    version: int
    total: int
    eta_minutes: int
    restrictions: Restrictions
    address: str
    city: City
    group_active: bool = False


class Order(BaseModel):
    order_id: str
    status: Status
    cart: Cart
    total: int
    placed_at: float
    cancel_until: float
    delivery_at: float
    cancellable: bool


class Result(BaseModel):
    ok: bool = True
    code: str = "OK"
    message: str = ""


class Results(Result):
    # Price floor for one eligible serving before applying the order budget.
    minimum_unit_price: Amount | None = None
    restaurants: list[Restaurant] = Field(default_factory=list)
    dishes: list[Dish] = Field(default_factory=list)


class CartResult(Result):
    cart: Cart | None = None


class Preview(CartResult):
    confirmation_id: str | None = None
    expires_at: float | None = None
    requires_second_confirmation: bool = False


class Outcome(Preview):
    order: Order | None = None


class Tracked(Result):
    order: Order | None = None


class Place(Strict):
    confirmation_id: str = Field(min_length=1, max_length=160)
