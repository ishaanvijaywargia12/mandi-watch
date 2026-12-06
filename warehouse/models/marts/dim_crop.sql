select
    md5(c.commodity) as crop_id,
    c.commodity,
    c.crop_name,
    c.crop_name_hi,
    c.crop_group,
    c.season,
    c.role
from {{ ref('crops') }} c
