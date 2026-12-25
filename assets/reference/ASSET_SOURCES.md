# Reusable character asset sources and integration rules

This project may reuse existing clothing, hair, footwear, and accessory meshes.
The first audited source is the official MakeHuman Community asset-pack catalog.

## Approved first-source candidates

The following packs are explicitly listed as CC0 mesh assets by the MakeHuman
Community. The pack pages list individual assets and their authors.

| Slot | Pack | Source page | Intended use |
|---|---|---|---|
| Hair | Hair 01 | https://static.makehumancommunity.org/assets/assetpacks/hair01.html | Low-poly and stylized hair |
| Tops | Shirts 01 | https://static.makehumancommunity.org/assets/assetpacks/shirts01.html | Shirts, sweaters, tops |
| Bottoms | Pants 01 | https://static.makehumancommunity.org/assets/assetpacks/pants01.html | Pants and shorts |
| Footwear | Shoes 01 | https://static.makehumancommunity.org/assets/assetpacks/shoes01.html | Shoes and boots |
| Dresses | Dress 01 | https://static.makehumancommunity.org/assets/assetpacks/dress01.html | Dresses |
| Accessories | Hats 01 / Glasses 01 | https://static.makehumancommunity.org/assets/assetpacks/hats01.html | Hats and glasses |

Official pack index: https://static.makehumancommunity.org/assets/assetpacks/

The official catalog identifies Hair 01, Shirts 01, Pants 01, Shoes 01,
Dress 01, Hats 01, and Glasses 01 as CC0 mesh asset packs. The MakeHuman
license page distinguishes the CC0 graphical assets from AGPL/GPL application
code. We will copy only the asset data, not import MPFB or MakeHuman runtime
code as a project dependency.

## Intake gate for every reused asset

Before an asset is admitted to the project:

1. Record its original pack, asset name, author, source URL, and exact license.
2. Preserve the source license/credit file and the original asset in the
   repository's asset-source folder.
3. Inspect its mesh density, topology, normals, scale, axes, and body fit.
4. Confirm that it matches the accepted faceted storybook style. High-poly,
   smooth, or incompatible assets are not accepted merely because they are free.
5. Adapt it to the complete-body reference mesh and the project's coordinate
   convention (-Y forward, +Z up).
6. Fit it to the body before rig binding; never solve a fit problem by moving
   the body silhouette.
7. Bind it to the corrected skeleton and run intersection, deformation, and
   render checks.
8. Keep provenance metadata on the imported object.

## Integration approach

MakeHuman clothes and hair are preferable first candidates because their
asset ecosystem targets the same human base-mesh family. Asset files and
metadata are imported as data and converted into project-owned Blender assets.
The final character builder must not require the MakeHuman or MPFB add-on to
be installed at runtime.

Do not bulk-import entire packs. Select individual assets after visual review,
then store only the useful, compatible meshes in the project's reusable
library. Asset packs can be large and include items that do not match the
project's target style.

## Current status

- Complete-body source mesh: already vendored under CC0.
- Full-body silhouette: accepted by visual review.
- Manual rest-rig reference: `manual_humanoid_rig.json`, extracted from the
  user's Blender 5.1 scene. It records all 19 bones, parent/connection data,
  rest positions, and orientation matrices. The supplied report classified
  all 57 segment samples inside the evaluated body.
- Procedural rig generation: now maps the manual reference coordinates to the
  generated body's bounds. Blender runtime build and visual validation are
  still required before acceptance.
- Previous base build: ratio 0.12, with 3,210 evaluated polygons in the
  user's manual reference report. The Trinity character integration now uses
  ratio 0.06, half the previous target density. Its evaluated polygon count
  must be recorded from the first Blender build; the ratio is not an exact
  face-count guarantee.
- Clothing, hair, and footwear packs: source candidates audited; individual
  asset intake and fit follow the corrected body/rig build and visual review.
- Production skinning and animation: not yet claimed or accepted.
