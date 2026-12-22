RANGES = [
    dict(name="ered_nimrais", snap=24.0, snap_min=500.0, w_pos=13.0, w_neg=13.0, q=1.25, jag=0.4, spur=0.5,
         pts=[(-2.98, -2.79), (-2.56, -2.71), (-2.13, -2.68), (-1.68, -2.63), (-1.14, -2.66), (-0.57, -2.74), (-0.09, -2.90), (0.32, -3.00), (0.67, -3.13), (0.99, -3.28)],
         h=[2300, 2700, 3000, 3200, 3300, 3200, 2900, 2700, 2500, 2200]),
    dict(name="ered_lithui", snap=22.0, snap_min=400.0, w_pos=5.5, w_neg=10.0, q=1.05, jag=0.4, spur=0.5,
         pts=[(1.373, -2.401), (2.184, -2.608), (2.772, -2.630), (3.298, -2.641), (4.352, -2.462), (5.589, -2.142)],
         h=[2200, 2800, 3050, 3050, 2850, 2500]),
    dict(name="lithui_arm", snap=0.0, snap_min=0.0, w_pos=5.0, w_neg=5.0, q=1.05, jag=0.35, spur=0.4,
         pts=[(1.80, -2.51), (1.78, -2.64), (1.775, -2.728)], h=[2400, 2100, 1700]),
    dict(name="durthang_spur", snap=0.0, snap_min=0.0, w_pos=6.0, w_neg=6.0, q=1.1, jag=0.35, spur=0.4,
         pts=[(1.57, -2.737), (1.66, -2.737), (1.745, -2.740)], h=[2300, 1900, 1700]),
    dict(name="barad_dur_spur", snap=0.0, snap_min=0.0, w_pos=7.0, w_neg=7.0, q=1.1, jag=0.35, spur=0.4,
         pts=[(2.272, -2.640), (2.275, -2.800), (2.275, -2.960)], h=[2400, 2200, 2100]),
    dict(name="ephel_arc", snap=18.0, snap_min=500.0, w_pos=11.0, w_neg=7.0, q=1.2, jag=0.35, spur=0.45,
         pts=[(1.665, -3.340), (1.737, -3.789), (1.765, -4.202), (1.816, -4.581), (1.986, -4.892), (2.263, -5.017), (2.721, -5.096), (3.224, -5.056), (3.676, -4.966), (4.117, -4.824), (4.519, -4.587), (4.819, -4.321), (5.248, -4.010)],
         h=[2100, 2000, 1900, 1800, 1700, 1700, 1700, 1600, 1600, 1500, 1500, 1400, 1300]),
    dict(name="ered_mithrin", snap=22.0, snap_min=500.0, w_pos=15.0, w_neg=15.0, q=1.2, jag=0.4, spur=0.5,
         pts=[(-0.326, 2.381), (0.194, 2.387), (1.054, 2.455), (1.399, 2.466), (1.676, 2.545), (2.134, 2.607), (3.351, 2.655)],
         h=[2400, 2700, 3000, 3100, 3000, 2800, 2500]),
    dict(name="withered_heath", snap=15.0, snap_min=400.0, w_pos=9.0, w_neg=9.0, q=1.2, jag=0.35, spur=0.4,
         pts=[(1.574, 2.438), (1.927, 2.336), (2.287, 2.299), (2.561, 2.254), (2.753, 2.243)],
         h=[1900, 1800, 1700, 1600, 1500]),
    dict(name="iron_hills", snap=15.0, snap_min=300.0, w_pos=11.0, w_neg=11.0, q=1.2, jag=0.4, spur=0.45,
         pts=[(3.09, 1.69), (3.53, 1.67), (4.50, 1.64)], h=[2300, 2600, 2200]),
    dict(name="mirkwood_mountains", snap=15.0, snap_min=300.0, w_pos=9.0, w_neg=9.0, q=1.2, jag=0.4, spur=0.45,
         pts=[(1.348, 0.577), (1.826, 0.639), (2.179, 0.744), (2.405, 0.803)], h=[1500, 1700, 1700, 1500]),
    dict(name="emyn_muil", snap=0.0, snap_min=0.0, w_pos=5.0, w_neg=5.0, q=0.7, jag=0.8, spur=0.7,
         pts=[(0.53, -2.10), (0.60, -2.14), (0.78, -2.06), (0.95, -1.97), (1.04, -1.905), (1.04, -1.835)],
         h=[520, 560, 600, 620, 640, 600]),
]

SUMMITS = [
    dict(name="Mindolluin", pt=(1.05805, -3.40836), h=3600.0, r=11.0, p=1.5),
    dict(name="Starkhorn", pt=(-1.06329, -2.68062), h=3500.0, r=10.0, p=1.5),
    dict(name="Dwimorberg", pt=(-1.01949, -2.593), h=3300.0, r=9.0, p=1.5),
    dict(name="Thrihyrne", pt=(-1.77468, -2.11234), h=3000.0, r=9.0, p=1.5),
    dict(name="Erebor", pt=(2.32974, 1.66052), h=3300.0, r=7.0, p=1.2),
    dict(name="Erebor south spur west", pt=(2.30, 1.58), h=1900.0, r=5.0, p=1.2),
    dict(name="Erebor south spur east", pt=(2.36, 1.58), h=1900.0, r=5.0, p=1.2),
]

VOLCANO = dict(name="Orodruin", pt=(2.11, -3.032), mound_r=14.0, mound_h=760.0, rim_r=1.4, cone_r=4.5, cone_h=680.0, rim_total=1370.0, crater_depth=130.0)

SUMMIT_NAMES = {"Mindolluin", "Starkhorn", "Dwimorberg", "Thrihyrne", "Erebor", "Orodruin"}

GAPS = [
    (1.644, -2.487, 4.5, 500.0),
    (1.762, -2.740, 3.0, 650.0),
    (1.6743, -3.2303, 0.7, 1900.0),
]

WALL = dict(
    name="ephel_duath_cirith_ungol",
    fade_km=6.0,
    flat_reach_km=30.0,
    west_w=8.0,
    west_q=1.3,
    jag_m=120.0,
    key=[
        dict(pt=(1.585, -2.780), crest=1900, trough_off=0.8, trough_h=1800, morgai_off=1.6, morgai_h=1700, plain_off=6.0, plain_h=1500),
        dict(pt=(1.610, -2.900), crest=2200, trough_off=0.6, trough_h=2000, morgai_off=1.2, morgai_h=1850, plain_off=3.6, plain_h=700),
        dict(pt=(1.635, -3.000), crest=2400, trough_off=0.5, trough_h=2200, morgai_off=1.0, morgai_h=2000, plain_off=2.8, plain_h=420),
        dict(pt=(1.660, -3.100), crest=2500, trough_off=0.3, trough_h=2350, morgai_off=0.6, morgai_h=2250, plain_off=2.0, plain_h=340),
        dict(pt=(1.679, -3.178), crest=2500, trough_off=0.25, trough_h=2150, morgai_off=0.5, morgai_h=2000, plain_off=1.8, plain_h=330),
        dict(pt=(1.677, -3.205), crest=2450, trough_off=0.4, trough_h=1300, morgai_off=0.75, morgai_h=1650, plain_off=1.75, plain_h=330),
        dict(pt=(1.674, -3.230), crest=2400, trough_off=0.4, trough_h=1100, morgai_off=0.75, morgai_h=1450, plain_off=1.75, plain_h=330),
        dict(pt=(1.670, -3.283), crest=2300, trough_off=0.5, trough_h=1050, morgai_off=1.0, morgai_h=1400, plain_off=2.2, plain_h=330),
        dict(pt=(1.665, -3.340), crest=2100, trough_off=1.5, trough_h=1000, morgai_off=2.6, morgai_h=1350, plain_off=4.0, plain_h=350),
    ],
)
