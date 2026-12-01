# Feel numbers: rules of thumb

These are commonly cited starting ranges from platformer design practice and community write-ups. They are rules of thumb, not measured facts, and they depend on genre, camera zoom and level design. Use them only to propose a first target when the user gave none, label them as such, and let the playtest overrule them. Units: world units (1 unit is about one character height in most 2D platformers), seconds.

## Starting ranges

| Parameter | Typical range | Notes |
|---|---|---|
| Jump height H | 2 to 4 character heights (full hold) | Must clear the tallest intended obstacle with margin; design levels from it. |
| Time to apex T | 0.30 to 0.55 s | Shorter = snappy and arcade, longer = floaty. Total airtime of a full jump is about T plus the fall time. |
| Gravity g | derived: 2H/T^2 | Do not tune g directly; tune H and T. |
| Jump speed v0 | derived: 2H/T | |
| Fall gravity multiplier | 1.3 to 2.0 | Heavier fall makes jumps feel committed; 1.0 feels like the moon. |
| Release cut (variable jump) | 0.35 to 0.6 | Tap height is about cut^2 of the full height (0.5 gives a quarter). Some games instead raise gravity on release; the probe measures either. |
| Terminal velocity | 1.5 to 3 times jump speed | Keeps long drops readable and collision-safe. Check tunnelling at high speed (continuous collision). |
| Max run speed | 5 to 12 units/s | Compare with screen width: crossing the screen in 1.5 to 3 s is common. |
| Accel time to max | 0.05 to 0.25 s | Under 0.05 reads as instant; over 0.3 reads as sluggish. |
| Decel (stop) time | 0.03 to 0.15 s | Stop distance = v * t / 2 for a linear ramp. |
| Air control | 0.5 to 1.0 of ground rates | 1.0 is common in tight platformers. |
| Coyote time | 0.08 to 0.15 s | Grace after leaving a ledge. About 5 to 9 frames at 60 fps. |
| Jump buffer | 0.10 to 0.15 s | Press shortly before landing still jumps. |
| Hang time at the apex | 0.1 to 0.3 s above 90% of height | Falls out of H and T; extra apex gravity reduction is another option, then measure it. |

## Relations worth knowing
- `g = 2H/T^2`, `v0 = 2H/T`, so `v0 = g*T`. Doubling T at fixed H quarters g.
- Horizontal reach of a full jump on flat ground is about `max_speed * (T + fall_time)` where `fall_time = sqrt(2H / (g * fall_mult))`.
- `accel_t95 = 0.95 * accel_time` for a linear ramp; an exponential ramp reaches 95% after about 3 time constants.
- Coyote and buffer are forgiveness, not feel: make them generous first, then trim if players exploit them.

## Tolerances to start from
- apex_h: 5% of target. t_apex: 8% (about one physics step at 0.4 s). accel_t95 and stop_dist: 10%. Spread of any metric across 30/60/144 fps: 2%. Tighten only if the controller can honestly meet it.
- Coyote and buffer windows are tested one physics step inside and a bit more than one step outside; they are not statistical.

## Pitfalls
- Frame-rate dependent physics (movement in Update, `deltaTime` integration): the same jump is higher at low fps.
- Explicit Euler (`pos += v*dt` after updating v) makes the real apex about `v0*dt/2` lower than `H`; at dt 0.02 and v0 15 that is 0.15 units (5% of 3).
- Changing `Time.fixedDeltaTime` after tuning changes arcs for any controller that uses Euler; retest.
- Slopes, one-way platforms and moving platforms change grounded timing; they need their own scenarios.
