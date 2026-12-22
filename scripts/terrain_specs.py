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
    dict(name="misty_moria", snap=0.0, snap_min=0.0, w_pos=12.0, w_neg=16.0, q=1.1, jag=0.3, spur=0.4,
         pts=[(-1.112, -0.470), (-1.146, -0.546), (-1.1498, -0.5745), (-1.1535, -0.603), (-1.1573, -0.6315), (-1.161, -0.660), (-1.172, -0.750)],
         h=[3500, 4100, 3700, 4100, 3700, 4100, 3600]),
    dict(name="misty_crest", snap=0.0, snap_min=0.0, w_pos=15.0, w_neg=16.0, q=1.1, jag=0.3, spur=0.4,
         pts=[(-1.112, -0.470), (-0.95, -0.22), (-0.78, -0.02), (-0.62, 0.30), (-0.50, 0.55), (-0.40, 0.85), (-0.37, 1.13), (-0.42, 1.55), (-0.47, 1.85)],
         h=[3500, 3500, 3600, 3800, 3900, 4000, 4100, 3700, 3300]),
    dict(name="misty_south", snap=0.0, snap_min=0.0, w_pos=14.0, w_neg=16.0, q=1.1, jag=0.3, spur=0.4,
         pts=[(-1.172, -0.750), (-1.346, -0.980), (-1.55, -1.30), (-1.709, -1.542)],
         h=[3600, 3400, 3200, 3000]),
]

SUMMITS = [
    dict(name="Mindolluin", pt=(1.05805, -3.40836), h=3600.0, r=11.0, p=1.5),
    dict(name="Starkhorn", pt=(-1.06329, -2.68062), h=3500.0, r=10.0, p=1.5, pin=0.92),
    dict(name="Dwimorberg", pt=(-1.01949, -2.593), h=3300.0, r=9.0, p=1.5),
    dict(name="Thrihyrne", pt=(-1.77468, -2.11234), h=3000.0, r=9.0, p=1.5),
    dict(name="Erebor", pt=(2.32974, 1.66052), h=3300.0, r=7.0, p=1.2),
    dict(name="Erebor south spur west", pt=(2.30, 1.58), h=1900.0, r=5.0, p=1.2),
    dict(name="Erebor south spur east", pt=(2.36, 1.58), h=1900.0, r=5.0, p=1.2),
    dict(name="Caradhras", pt=(-1.146, -0.546), h=4650.0, r=7.5, p=1.4, pin=1.0,
         snow=dict(r=5.0, floor=4000.0, soft=300.0, flat=0.0, cliff=1.0, gain=1.0),
         tint=dict(r=5.0, amount=0.6, color="rock_red")),
    dict(name="Fanuidhol", pt=(-1.1535, -0.603), h=4450.0, r=6.5, p=1.4, pin=0.95,
         snow=dict(r=5.0, floor=4150.0, soft=250.0, flat=0.0, cliff=1.0, gain=0.7),
         tint=dict(r=5.0, amount=0.7, color="rock_grey")),
    dict(name="Celebdil", pt=(-1.161, -0.660), h=4700.0, r=8.0, p=1.4, pin=0.966,
         snow=dict(r=7.0, floor=2700.0, soft=500.0, flat=0.92, cliff=0.15, gain=1.0)),
    dict(name="Methedras", pt=(-1.709, -1.542), h=4300.0, r=7.0, p=1.4, pin=0.95),
    dict(name="Tol Brandir", pt=(0.704, -2.277), h=700.0, r=2.5, p=1.1),
    dict(name="Hill of Narchost", pt=(1.6281, -2.4799), h=2000.0, r=2.0, p=1.2, pin=0.9),
    dict(name="Hill of Carchost", pt=(1.6281, -2.4939), h=2000.0, r=2.0, p=1.2, pin=0.9),
    dict(name="Mount Gram", pt=(-1.4000, 2.2500), h=1700.0, r=3.0, p=1.2, pin=0.9),
    dict(name="Pinnacle of the Eagles", pt=(0.1900, 0.8900), h=2400.0, r=3.0, p=1.3),
    dict(name="Erech", pt=(-1.1120, -2.8630), h=950.0, r=3.0, p=1.2),
]

VOLCANO = dict(name="Orodruin", pt=(2.11, -3.032), mound_r=6.5, mound_h=780.0, rim_r=0.9, cone_r=2.6, cone_h=945.0, rim_total=1560.0, crater_depth=320.0)

SUMMIT_NAMES = {"Mindolluin", "Starkhorn", "Dwimorberg", "Thrihyrne", "Erebor", "Orodruin", "Caradhras", "Fanuidhol", "Celebdil", "Methedras", "Tol Brandir", "Hill of Narchost", "Hill of Carchost", "Erech", "Mount Gram", "Pinnacle of the Eagles"}

GAPS = [
    (1.644, -2.487, 4.5, 500.0),
    (1.762, -2.740, 3.0, 650.0),
    (1.6743, -3.2303, 0.7, 1900.0),
    (-1.0978, -0.5486, 2.5, 2700.0),
    (-1.3758, -0.7050, 3.5, 1650.0),
]

RELAX = [
    dict(lon0=-1.95, lon1=-1.25, lat0=-1.80, lat1=-1.15, knee=1800.0, sigma_km=7.0, warp_km=9.0, warp_wl_km=30.0, feather=0.08),
    dict(lon0=-1.45, lon1=0.12, lat0=-1.10, lat1=1.70, knee=1800.0, sigma_km=3.0, warp_km=9.0, warp_wl_km=30.0, feather=0.08),
]

GORGE = dict(wall_m_per_px=120.0, max_cut_m=450.0, min_cut_m=15.0)

DALES = [
    dict(name="dimrill", reach=22.0, floor_w=1.0, slope_pos=140.0, slope_neg=100.0, noise=0.25,
         pts=[(-0.998, -0.600), (-0.992, -0.625), (-0.984, -0.655), (-0.955, -0.690), (-0.925, -0.720), (-0.890, -0.770), (-0.860, -0.830)],
         floor=[1900, 1800, 1700, 1550, 1350, 1000, 600]),
]

INDIVIDUAL = dict(cell=4, seed_sigma_km=2.4, spacing_km=6.7, min_h=1300.0, amp_lo=0.55, amp_hi=1.0, radius_km=7.0, stretch=1.8,
                  warp_km=12.0, warp=0.35, power=0.9, cirque_amp=0.7, pivot=900.0, col_gain=0.75, peak_gain=1.3,
                  w0=1000.0, w1=1700.0, cirque_depth=260.0, cirque_h0=1800.0, cirque_h1=2400.0)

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

ISLANDS = [(0.704, -2.277, 1.5)]

EASE = [
    dict(pt=(-1.366, -1.030), r_in_km=15.0, r_out_km=30.0, knee=2000.0, top_h=4000.0),
    dict(pt=(-0.878, -0.320), r_in_km=15.0, r_out_km=30.0, knee=2000.0, top_h=4000.0),
]
