-- New and upcoming games, chosen by the refresh once a week.

-- When the game was last picked from Steam's best-seller or most-wishlisted list; NULL: not
-- in the current pick. The release date then says which of the two lists it belongs to, so a
-- game moves over by itself on the day it's out.
ALTER TABLE games ADD COLUMN IF NOT EXISTS listed_on date;
-- {"header": url, "capsule": url, "hero": url}, only those not at Steam's usual addresses.
ALTER TABLE games ADD COLUMN IF NOT EXISTS art jsonb;
