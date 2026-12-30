import math
import numpy as np


def make_rot_x(deg):
    a = math.radians(deg); c, s = math.cos(a), math.sin(a)
    return np.array([[1.0, 0.0, 0.0], [0.0, c, -s], [0.0, s, c]], dtype=np.float64)


def make_rot_y(deg):
    a = math.radians(deg); c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]], dtype=np.float64)


def make_rot_z(deg):
    a = math.radians(deg); c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]], dtype=np.float64)


def slerp_mat(R0, R1, t):
    """Smooth interpolation between two 3x3 rotation matrices for t in [0, 1]."""
    if t <= 0.0:
        return R0.copy()
    if t >= 1.0:
        return R1.copy()
    dR = R0.T @ R1
    tr = max(-1.0, min(3.0, float(dR[0, 0] + dR[1, 1] + dR[2, 2])))
    ang = math.acos(max(-1.0, min(1.0, (tr - 1.0) * 0.5)))
    if ang < 1e-6:
        return R0.copy()
    axis = np.array([dR[2, 1] - dR[1, 2], dR[0, 2] - dR[2, 0], dR[1, 0] - dR[0, 1]], dtype=np.float64)
    ln = np.linalg.norm(axis)
    if ln < 1e-8:
        return R0.copy()
    axis /= ln
    a = ang * t
    ca, sa = math.cos(a), math.sin(a)
    K = np.array([[0.0, -axis[2], axis[1]], [axis[2], 0.0, -axis[0]], [-axis[1], axis[0], 0.0]], dtype=np.float64)
    step = np.eye(3) + sa * K + (1.0 - ca) * (K @ K)
    return R0 @ step


def apply_sanrio_custom_clips(cname, F, bones, b_idx, parent_tree, P_new, is_kuromi):
    """
    Returns (R_local_dict, root_dp, face_override) for clips that need bespoke 2.2-head bipedal Sanrio
    plush choreography (plush sitting, Nesoberi tummy-lie & sleep, cheek-paw cute pose, upright 360 twirl, etc.),
    or None to use standard FK-retargeted clip rotations.
    """
    handled = {
        'sit', 'sit_loop', 'load', 'stare', 'loaf', 'groom', 'scratch', 'yawn',
        'lie', 'lie_loop', 'sleep_in', 'sleep', 'wake',
        'please', 'cry', 'roll', 'belly', 'tap_l', 'tap_r', 'both'
    }
    if cname not in handled:
        return None

    I3 = np.eye(3, dtype=np.float64)
    R_loc = {b: np.tile(I3[None, :, :], (F, 1, 1)) for b in bones}
    root_dp = np.zeros((F, 3), dtype=np.float64)
    face_mode = [None] * F  # None = keep clip's face visibility, or (eye_bone, mouth_bone)

    happy_eye = 'eyes_happy' if is_kuromi else 'eyes_blank'
    spark_eye = 'eyes_sparkle' if is_kuromi else 'eyes_def'
    cry_eye   = 'eyes_worried' if is_kuromi else 'eyes_teary'
    open_mouth = 'mouth_grin' if is_kuromi else 'mouth_yaha'
    def_mouth  = 'mouth_def' if is_kuromi else 'mouth_pout'
    cry_mouth  = 'mouth_wobble' if is_kuromi else 'mouth_blep'

    # Canonical Sanrio Plush Sitting local rotations (feet kicked forward in front of butt!)
    R_sit_legL = make_rot_z(-10.0) @ make_rot_x(-78.0)
    R_sit_legR = make_rot_z(+10.0) @ make_rot_x(-78.0)
    R_sit_armL = make_rot_x(-22.0) @ make_rot_y(+16.0)
    R_sit_armR = make_rot_x(-22.0) @ make_rot_y(-16.0)

    # Canonical Nesoberi (tummy-lie looking forward) local rotations
    R_neso_hips  = make_rot_x(+66.0)
    R_neso_spine = make_rot_x(-10.0)
    R_neso_neck  = make_rot_x(-24.0)
    R_neso_head  = make_rot_x(-26.0)
    R_neso_armL  = make_rot_x(-62.0) @ make_rot_y(+36.0)
    R_neso_armR  = make_rot_x(-62.0) @ make_rot_y(-36.0)
    R_neso_legL  = make_rot_x(+16.0) @ make_rot_z(-6.0)
    R_neso_legR  = make_rot_x(+16.0) @ make_rot_z(+6.0)

    # Canonical Nesoberi Sleep local rotations (cozy sleeping face & closed eyes clearly visible!)
    R_slp_hips  = make_rot_x(+65.0)
    R_slp_spine = make_rot_x(-8.0)
    R_slp_neck  = make_rot_x(-21.0)
    R_slp_head  = make_rot_x(-21.0) @ make_rot_y(+11.0)
    R_slp_armL  = make_rot_x(-68.0) @ make_rot_y(+42.0)
    R_slp_armR  = make_rot_x(-68.0) @ make_rot_y(-42.0)

    # Cheek-paw raise (both hands lifted clearly beside rosy cheeks above collar/capelet!)
    R_cheek_armL = make_rot_x(-136.0) @ make_rot_y(+20.0)
    R_cheek_armR = make_rot_x(-136.0) @ make_rot_y(-20.0)

    for f in range(F):
        u = f / float(max(1, F - 1))
        ph = (f / float(max(1, F))) * 2.0 * math.pi

        if cname == 'sit':
            e = 0.5 - 0.5 * math.cos(u * math.pi)
            R_loc['leg.L'][f] = slerp_mat(I3, R_sit_legL, e)
            R_loc['leg.R'][f] = slerp_mat(I3, R_sit_legR, e)
            R_loc['arm.L'][f] = slerp_mat(I3, R_sit_armL, e)
            R_loc['arm.R'][f] = slerp_mat(I3, R_sit_armR, e)
            R_loc['head'][f]  = make_rot_x(3.0 * math.sin(u * math.pi))

        elif cname in ('sit_loop', 'load', 'stare'):
            breath = math.sin(ph)
            sway = math.sin(ph) * (4.0 if cname == 'load' else 2.2)
            R_loc['hips'][f]  = make_rot_x(-2.0 + 1.0 * breath)
            R_loc['leg.L'][f] = R_sit_legL @ make_rot_x(2.5 * math.sin(ph))
            R_loc['leg.R'][f] = R_sit_legR @ make_rot_x(-2.5 * math.sin(ph))
            R_loc['arm.L'][f] = R_sit_armL @ make_rot_x(2.0 * breath)
            R_loc['arm.R'][f] = R_sit_armR @ make_rot_x(2.0 * breath)
            R_loc['head'][f]  = make_rot_y(sway) @ make_rot_x(1.8 * math.cos(ph))
            R_loc['tail1'][f] = make_rot_z(8.0 * math.sin(ph))
            if 'tail2' in R_loc:
                R_loc['tail2'][f] = make_rot_z(10.0 * math.sin(ph - 0.6))
                R_loc['tail3'][f] = make_rot_z(10.0 * math.sin(ph - 1.1))

        elif cname == 'loaf':
            # Cozy tucked plush sit with both paws folded neatly on tummy!
            breath = math.sin(ph)
            R_loc['hips'][f]  = make_rot_x(-3.0 + 1.2 * breath)
            R_loc['leg.L'][f] = make_rot_z(-6.0) @ make_rot_x(-74.0)
            R_loc['leg.R'][f] = make_rot_z(+6.0) @ make_rot_x(-74.0)
            R_loc['arm.L'][f] = make_rot_x(-72.0) @ make_rot_y(+48.0)
            R_loc['arm.R'][f] = make_rot_x(-72.0) @ make_rot_y(-48.0)
            R_loc['head'][f]  = make_rot_y(2.5 * math.sin(ph)) @ make_rot_x(2.5 + 1.5 * breath)
            R_loc['tail1'][f] = make_rot_z(5.0 * math.sin(ph))
            face_mode[f] = (happy_eye if (0.35 < (f / float(F)) < 0.75) else 'eyes_def', def_mouth)

        elif cname == 'groom':
            # Sitting upright brushing rosy cheek adorably with right paw!
            rub = math.sin(ph * 2.0)
            R_loc['leg.L'][f] = R_sit_legL
            R_loc['leg.R'][f] = R_sit_legR
            R_loc['arm.L'][f] = R_sit_armL
            R_loc['arm.R'][f] = make_rot_x(-114.0 + 12.0 * rub) @ make_rot_y(-50.0)
            R_loc['head'][f]  = make_rot_y(-6.0) @ make_rot_z(3.0 * rub) @ make_rot_x(3.0 * rub)
            R_loc['tail1'][f] = make_rot_z(9.0 * math.sin(ph))
            face_mode[f] = (happy_eye, def_mouth)

        elif cname == 'scratch':
            # Sitting upright tilting head into left paw scratching near hood ear!
            scr = math.sin(ph * 2.0)
            R_loc['leg.L'][f] = R_sit_legL
            R_loc['leg.R'][f] = R_sit_legR
            R_loc['arm.R'][f] = R_sit_armR
            R_loc['arm.L'][f] = make_rot_x(-132.0 + 14.0 * scr) @ make_rot_y(+42.0)
            R_loc['head'][f]  = make_rot_y(+11.0) @ make_rot_x(3.0 * scr)
            R_loc['ear.L'][f] = make_rot_y(+6.0 * scr)
            face_mode[f] = ('eyes_shut', def_mouth)

        elif cname == 'yawn':
            # Sitting plush yawn: one paw covers mouth while leaning back in a sleepy stretch!
            env = math.sin(u * math.pi) ** 0.85
            R_loc['hips'][f]  = make_rot_x(-6.0 * env)
            R_loc['chest'][f] = make_rot_x(-6.0 * env)
            R_loc['leg.L'][f] = R_sit_legL
            R_loc['leg.R'][f] = R_sit_legR
            R_loc['arm.L'][f] = slerp_mat(R_sit_armL, make_rot_x(-116.0) @ make_rot_y(+54.0), env)
            R_loc['arm.R'][f] = slerp_mat(R_sit_armR, make_rot_x(-45.0) @ make_rot_y(-10.0), env)
            R_loc['head'][f]  = make_rot_x(-10.0 * env) @ make_rot_y(4.0 * env)
            face_mode[f] = ('eyes_shut' if env > 0.25 else 'eyes_def', open_mouth if env > 0.38 else def_mouth)

        elif cname == 'lie':
            # Smooth transition from plush sit -> Nesoberi tummy-lie!
            e = 0.5 - 0.5 * math.cos(u * math.pi)
            R_loc['hips'][f]  = slerp_mat(I3, R_neso_hips, e)
            R_loc['spine'][f] = slerp_mat(I3, R_neso_spine, e)
            R_loc['neck'][f]  = slerp_mat(I3, R_neso_neck, e)
            R_loc['head'][f]  = slerp_mat(I3, R_neso_head, e)
            R_loc['arm.L'][f] = slerp_mat(R_sit_armL, R_neso_armL, e)
            R_loc['arm.R'][f] = slerp_mat(R_sit_armR, R_neso_armR, e)
            R_loc['leg.L'][f] = slerp_mat(R_sit_legL, R_neso_legL, e)
            R_loc['leg.R'][f] = slerp_mat(R_sit_legR, R_neso_legR, e)

        elif cname == 'lie_loop':
            # Adorable Sanrio Nesoberi tummy-lie kicking short feet behind her!
            kick = math.sin(ph * 2.0)
            sway = math.sin(ph)
            R_loc['hips'][f]  = R_neso_hips
            R_loc['spine'][f] = R_neso_spine
            R_loc['neck'][f]  = R_neso_neck
            R_loc['head'][f]  = R_neso_head @ make_rot_y(3.5 * sway)
            R_loc['arm.L'][f] = R_neso_armL
            R_loc['arm.R'][f] = R_neso_armR
            R_loc['leg.L'][f] = R_neso_legL @ make_rot_x(14.0 * kick)
            R_loc['leg.R'][f] = R_neso_legR @ make_rot_x(-14.0 * kick)
            R_loc['tail1'][f] = make_rot_x(-28.0) @ make_rot_z(10.0 * sway)
            if 'tail2' in R_loc:
                R_loc['tail2'][f] = make_rot_z(10.0 * math.sin(ph - 0.6))

        elif cname == 'sleep_in':
            e = 0.5 - 0.5 * math.cos(u * math.pi)
            R_loc['hips'][f]  = slerp_mat(R_neso_hips, R_slp_hips, e)
            R_loc['spine'][f] = slerp_mat(R_neso_spine, R_slp_spine, e)
            R_loc['neck'][f]  = slerp_mat(R_neso_neck, R_slp_neck, e)
            R_loc['head'][f]  = slerp_mat(R_neso_head, R_slp_head, e)
            R_loc['arm.L'][f] = slerp_mat(R_neso_armL, R_slp_armL, e)
            R_loc['arm.R'][f] = slerp_mat(R_neso_armR, R_slp_armR, e)
            R_loc['leg.L'][f] = R_neso_legL
            R_loc['leg.R'][f] = R_neso_legR
            R_loc['tail1'][f] = make_rot_x(-30.0 * e)
            face_mode[f] = ('eyes_shut' if e > 0.35 else 'eyes_def', def_mouth)

        elif cname == 'sleep':
            # Peaceful Nesoberi nap resting head on folded paws with slow breathing!
            br = math.sin(ph)
            R_loc['hips'][f]  = R_slp_hips @ make_rot_x(1.2 * br)
            R_loc['spine'][f] = R_slp_spine
            R_loc['neck'][f]  = R_slp_neck
            R_loc['head'][f]  = R_slp_head @ make_rot_x(1.8 * br)
            R_loc['arm.L'][f] = R_slp_armL
            R_loc['arm.R'][f] = R_slp_armR
            R_loc['leg.L'][f] = R_neso_legL
            R_loc['leg.R'][f] = R_neso_legR
            R_loc['tail1'][f] = make_rot_x(-32.0) @ make_rot_z(3.0 * br)
            face_mode[f] = ('eyes_shut', 'mouth_closed' if is_kuromi else def_mouth)

        elif cname == 'wake':
            # Rise from Nesoberi sleep -> morning arm stretch -> stand ready!
            e = 0.5 - 0.5 * math.cos(u * math.pi)
            stretch = math.sin(u * math.pi) ** 1.4
            R_loc['hips'][f]  = slerp_mat(R_slp_hips, I3, e)
            R_loc['spine'][f] = slerp_mat(R_slp_spine, make_rot_x(-6.0 * stretch), e)
            R_loc['neck'][f]  = slerp_mat(R_slp_neck, I3, e)
            R_loc['head'][f]  = slerp_mat(R_slp_head, make_rot_x(-8.0 * stretch), e)
            R_str_L = make_rot_x(-145.0) @ make_rot_y(+18.0)
            R_str_R = make_rot_x(-145.0) @ make_rot_y(-18.0)
            if u < 0.55:
                t1 = u / 0.55
                R_loc['arm.L'][f] = slerp_mat(R_slp_armL, R_str_L, t1)
                R_loc['arm.R'][f] = slerp_mat(R_slp_armR, R_str_R, t1)
            else:
                t2 = (u - 0.55) / 0.45
                R_loc['arm.L'][f] = slerp_mat(R_str_L, I3, t2)
                R_loc['arm.R'][f] = slerp_mat(R_str_R, I3, t2)
            R_loc['leg.L'][f] = slerp_mat(R_neso_legL, I3, e)
            R_loc['leg.R'][f] = slerp_mat(R_neso_legR, I3, e)
            face_mode[f] = ('eyes_shut' if u < 0.45 else happy_eye if u < 0.85 else 'eyes_def', def_mouth)

        elif cname == 'please':
            # Both dainty hands raised up beside rosy cheeks + adorable rhythmic head tilt & bounce!
            env = math.sin(min(1.0, min(f, F - 1 - f) / max(1.0, F * 0.16)) * 0.5 * math.pi)
            sway = math.sin(u * 4.0 * math.pi) * env
            hop = abs(math.sin(u * 4.0 * math.pi)) * 0.018 * env
            root_dp[f, 2] = hop
            R_loc['hips'][f]  = make_rot_z(4.0 * sway)
            R_loc['head'][f]  = make_rot_y(10.0 * sway) @ make_rot_x(-4.0 * env)
            R_loc['arm.L'][f] = slerp_mat(I3, R_cheek_armL @ make_rot_x(8.0 * sway), env)
            R_loc['arm.R'][f] = slerp_mat(I3, R_cheek_armR @ make_rot_x(-8.0 * sway), env)
            R_loc['leg.L'][f] = make_rot_x(-10.0 * sway)
            R_loc['leg.R'][f] = make_rot_x(+10.0 * sway)
            R_loc['tail1'][f] = make_rot_z(16.0 * sway)
            if 'tail2' in R_loc:
                R_loc['tail2'][f] = make_rot_z(14.0 * sway)
            face_mode[f] = (happy_eye if env > 0.2 else 'eyes_def', open_mouth if env > 0.2 else def_mouth)

        elif cname == 'cry':
            # Both hands raised rubbing teary cheeks + gentle sobbing tremble & drooping ears!
            env = math.sin(min(1.0, min(f, F - 1 - f) / max(1.0, F * 0.16)) * 0.5 * math.pi)
            trem = math.sin(f * 1.15) * env
            R_cry_L = make_rot_x(-124.0 + 6.0 * trem) @ make_rot_y(+56.0)
            R_cry_R = make_rot_x(-124.0 - 6.0 * trem) @ make_rot_y(-56.0)
            R_loc['chest'][f] = make_rot_x(7.0 * env + 1.8 * trem)
            R_loc['head'][f]  = make_rot_x(10.0 * env + 2.0 * trem) @ make_rot_y(3.0 * math.sin(u * 3.0 * math.pi))
            R_loc['arm.L'][f] = slerp_mat(I3, R_cry_L, env)
            R_loc['arm.R'][f] = slerp_mat(I3, R_cry_R, env)
            R_loc['ear.L'][f] = make_rot_y(-12.0 * env) @ make_rot_x(8.0 * env)
            R_loc['ear.R'][f] = make_rot_y(+12.0 * env) @ make_rot_x(8.0 * env)
            face_mode[f] = (cry_eye, cry_mouth)

        elif cname in ('tap_l', 'tap_r', 'both'):
            env = math.sin(u * math.pi)
            wave = math.sin(u * 3.0 * math.pi) * env
            if cname in ('tap_l', 'both'):
                R_loc['arm.L'][f] = slerp_mat(I3, make_rot_x(-136.0) @ make_rot_y(+24.0) @ make_rot_z(14.0 * wave), env)
            if cname in ('tap_r', 'both'):
                R_loc['arm.R'][f] = slerp_mat(I3, make_rot_x(-136.0) @ make_rot_y(-24.0) @ make_rot_z(-14.0 * wave), env)
            if cname == 'both':
                root_dp[f, 2] = 0.038 * (env ** 1.2)
            R_loc['head'][f] = make_rot_x(-5.0 * env) @ make_rot_y((6.0 if cname == 'tap_l' else -6.0 if cname == 'tap_r' else 0.0) * env)
            face_mode[f] = (happy_eye if env > 0.35 else spark_eye, open_mouth if env > 0.3 else def_mouth)

        elif cname == 'roll':
            # Cheerful 360° upright ballet pirouette spin (never stabs hood ears upside-down into the floor!)
            ang = (f / float(max(1, F))) * 360.0
            hop = 0.034 * math.sin((f / float(max(1, F))) * math.pi)
            root_dp[f, 2] = hop
            R_loc['hips'][f]  = make_rot_z(ang) @ make_rot_x(-4.0)
            R_loc['arm.L'][f] = make_rot_x(-65.0) @ make_rot_y(-18.0)
            R_loc['arm.R'][f] = make_rot_x(-65.0) @ make_rot_y(+18.0)
            R_loc['leg.L'][f] = make_rot_x(-16.0)
            R_loc['leg.R'][f] = make_rot_x(+12.0)
            R_loc['tail1'][f] = make_rot_z(-18.0)
            face_mode[f] = (happy_eye, open_mouth)

        elif cname == 'belly':
            # Cozy reclined sit-back kicking short little feet & waving paws happily!
            env = math.sin(min(1.0, min(f, F - 1 - f) / max(1.0, F * 0.18)) * 0.5 * math.pi)
            kick = math.sin(u * 6.0 * math.pi) * env
            R_loc['hips'][f]  = make_rot_x(-38.0 * env)
            R_loc['neck'][f]  = make_rot_x(+14.0 * env)
            R_loc['head'][f]  = make_rot_x(+14.0 * env) @ make_rot_y(6.0 * kick)
            R_loc['leg.L'][f] = slerp_mat(I3, make_rot_x(-68.0 + 20.0 * kick) @ make_rot_z(-8.0), env)
            R_loc['leg.R'][f] = slerp_mat(I3, make_rot_x(-68.0 - 20.0 * kick) @ make_rot_z(+8.0), env)
            R_loc['arm.L'][f] = slerp_mat(I3, make_rot_x(-96.0 + 14.0 * kick) @ make_rot_y(+36.0), env)
            R_loc['arm.R'][f] = slerp_mat(I3, make_rot_x(-96.0 - 14.0 * kick) @ make_rot_y(-36.0), env)
            R_loc['tail1'][f] = make_rot_z(14.0 * kick)
            face_mode[f] = (happy_eye if env > 0.25 else 'eyes_def', open_mouth if env > 0.35 else def_mouth)

    return R_loc, root_dp, face_mode
