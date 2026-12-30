import os
import math
import struct
import zlib
import numpy as np

SCRATCH = r'C:\Users\허희진\.gemini\antigravity\brain\495fa7e1-7ed4-4c8c-a444-b36a59f081ee\scratch'
MODELS_DIR = os.path.join(SCRATCH, 'models')

# Studio light direction for soft 3D plush shading (when f0.w = 1.0, pattern = 0)
LIGHT_DIR = np.array([-0.24, -0.58, 0.77], dtype=np.float64)
LIGHT_DIR /= np.linalg.norm(LIGHT_DIR)


def load_raw_cat3(name):
    raw = open(os.path.join(MODELS_DIR, name + '.raw'), 'rb').read()
    pos = 4
    bone_cnt, vert_cnt, tri_cnt = struct.unpack_from('<iii', raw, pos)
    pos += 12
    bones, invs = [], []
    for _ in range(bone_cnt):
        nl = raw[pos]; pos += 1
        bones.append(raw[pos:pos + nl].decode('ascii')); pos += nl
        invs.append(struct.unpack_from('<12f', raw, pos)); pos += 48
    pos += vert_cnt * 52 + vert_cnt * 4 + tri_cnt * 4
    clip_cnt = struct.unpack_from('<i', raw, pos)[0]; pos += 4
    clips = []
    for _ in range(clip_cnt):
        nl = raw[pos]; pos += 1
        cname = raw[pos:pos + nl].decode('ascii'); pos += nl
        cnt = struct.unpack_from('<i', raw, pos)[0]; pos += 4
        loop = raw[pos]; pos += 1
        secs = struct.unpack_from('<f', raw, pos)[0]; pos += 4
        frames = struct.unpack_from('<H', raw, pos)[0]; pos += 2
        fps = raw[pos]; pos += 1
        data = np.frombuffer(raw, dtype='<f4', count=cnt * bone_cnt * 10, offset=pos).reshape(cnt, bone_cnt, 10).copy()
        pos += cnt * bone_cnt * 40
        clips.append({
            'name': cname, 'count': cnt, 'loop': loop,
            'seconds': secs, 'frames': frames, 'fps': fps, 'data': data
        })
    return bones, invs, clips


def retarget_bone_pivot(bones, invs, clips, bone_name, new_world_pivot, motion_scale=0.72):
    """
    Shifts a bone's rest pivot in BOTH its 3x4 Inverse bind matrix AND all animation clip translations,
    preserving Skin(idle) == Identity while rotating cleanly around the slimmed body joint!
    """
    bi = bones.index(bone_name)
    inv = np.asarray(invs[bi], dtype=np.float64).reshape(3, 4)
    R_T = inv[:, :3]
    old_pivot = -(R_T.T @ inv[:, 3])
    new_p = np.asarray(new_world_pivot, dtype=np.float64)
    new_inv_t = -(R_T @ new_p)
    new_inv = np.column_stack([R_T, new_inv_t]).reshape(12)
    invs[bi] = tuple(float(x) for x in new_inv)

    for cl in clips:
        old_pos = cl['data'][:, bi, :3].astype(np.float64)
        cl['data'][:, bi, :3] = (new_p[None, :] + (old_pos - old_pivot[None, :]) * motion_scale).astype(np.float32)


class MeshBuilder:
    def __init__(self, bone_names):
        self.bone_names = list(bone_names)
        self.bone_idx = {n: i for i, n in enumerate(self.bone_names)}
        self.verts = []
        self.bones = []
        self.tris = []

    def _pack_weights(self, weights_dict):
        items = [(self.bone_idx[k], float(v)) for k, v in weights_dict.items() if v > 1e-5]
        if not items:
            items = [(0, 1.0)]
        items.sort(key=lambda x: -x[1])
        items = items[:4]
        tot = sum(w for _, w in items)
        items = [(b, w / tot) for b, w in items]
        while len(items) < 4:
            items.append((0, 0.0))
        b4 = tuple(b for b, _ in items)
        w4 = tuple(w for _, w in items)
        return b4, w4

    def _shade_f0(self, normal, shaded=True, scale=1.0):
        if not shaded:
            return (-0.05, -0.05, -0.05, -0.05)
        n = np.asarray(normal, dtype=np.float64)
        ln = np.linalg.norm(n)
        if ln > 1e-8:
            n = n / ln
        else:
            n = np.array([0.0, -1.0, 0.0])
        d = float(np.dot(n, LIGHT_DIR))
        val = max(-0.135, min(0.075, (0.105 * d - 0.025) * scale))
        return (val, -0.05, -0.05, 1.0)

    def add_vert(self, pos, normal, mat_id, weights_dict, shaded=True, shade_scale=1.0):
        idx = len(self.verts)
        f0 = self._shade_f0(normal, shaded=shaded, scale=shade_scale)
        b4, w4 = self._pack_weights(weights_dict)
        self.verts.append((
            float(pos[0]), float(pos[1]), float(pos[2]),
            f0[0], f0[1], f0[2], f0[3],
            -0.05, float(mat_id),
            w4[0], w4[1], w4[2], w4[3]
        ))
        self.bones.append(b4)
        return idx

    def add_tri(self, a, b, c):
        if a != b and b != c and a != c:
            self.tris.extend((a, b, c))

    def add_quad(self, a, b, c, d):
        self.add_tri(a, b, c)
        self.add_tri(a, c, d)

    def add_grid(self, pos_grid, norm_grid, mat_id, weight_fn, shaded=True, shade_scale=1.0, wrap_u=False, flip=False):
        nu, nv = pos_grid.shape[:2]
        idx_grid = np.zeros((nu, nv), dtype=np.int32)
        for iu in range(nu):
            for iv in range(nv):
                p = pos_grid[iu, iv]
                n = norm_grid[iu, iv]
                w = weight_fn(p, iu / max(1, nu - 1), iv / max(1, nv - 1))
                idx_grid[iu, iv] = self.add_vert(p, n, mat_id, w, shaded=shaded, shade_scale=shade_scale)
        u_max = nu if wrap_u else nu - 1
        for iu in range(u_max):
            iu1 = (iu + 1) % nu
            for iv in range(nv - 1):
                a = int(idx_grid[iu, iv])
                b = int(idx_grid[iu1, iv])
                c = int(idx_grid[iu1, iv + 1])
                d = int(idx_grid[iu, iv + 1])
                p_a = pos_grid[iu, iv]
                p_b = pos_grid[iu1, iv]
                p_c = pos_grid[iu1, iv + 1]
                p_d = pos_grid[iu, iv + 1]
                n_avg = (norm_grid[iu, iv] + norm_grid[iu1, iv] + norm_grid[iu1, iv + 1] + norm_grid[iu, iv + 1]) * 0.25
                cr = np.cross(p_b - p_a, p_c - p_a) + np.cross(p_c - p_a, p_d - p_a)
                if (np.dot(cr, n_avg) < 0.0) ^ flip:
                    self.add_quad(a, d, c, b)
                else:
                    self.add_quad(a, b, c, d)

    def add_ellipsoid(self, center, radii, mat_id, weight_fn, nu=40, nv=28, shaded=True, shade_scale=1.0, rot=None):
        cx, cy, cz = center
        rx, ry, rz = radii
        R = np.eye(3) if rot is None else np.asarray(rot, dtype=np.float64)
        us = np.linspace(0.0, 2.0 * math.pi, nu, endpoint=False)
        vs = np.linspace(-0.5 * math.pi, 0.5 * math.pi, nv)
        P = np.zeros((nu, nv, 3), dtype=np.float64)
        N = np.zeros((nu, nv, 3), dtype=np.float64)
        for iu, u in enumerate(us):
            cu, su = math.cos(u), math.sin(u)
            for iv, v in enumerate(vs):
                cv, sv = math.cos(v), math.sin(v)
                local_p = np.array([rx * cv * cu, ry * cv * su, rz * sv])
                local_n = np.array([cv * cu / rx, cv * su / ry, sv / rz])
                ln = np.linalg.norm(local_n)
                if ln > 1e-8:
                    local_n /= ln
                else:
                    local_n = np.array([0.0, 0.0, 1.0 if sv >= 0 else -1.0])
                P[iu, iv] = R @ local_p + np.array([cx, cy, cz])
                N[iu, iv] = R @ local_n
        self.add_grid(P, N, mat_id, weight_fn, shaded=shaded, shade_scale=shade_scale, wrap_u=True)

    def add_swept_tube(self, centers, radii_xy, mat_id, weight_fn, nu=24, cap_start=True, cap_end=True, shaded=True, shade_scale=1.0, up_hint=(0.0, 1.0, 0.0)):
        pts = np.asarray(centers, dtype=np.float64)
        n_rings = len(pts)
        rads = np.asarray(radii_xy, dtype=np.float64)
        if rads.ndim == 1:
            rads = np.stack([rads, rads], axis=-1)

        tangents = np.zeros_like(pts)
        for i in range(n_rings):
            if i == 0:
                t = pts[1] - pts[0]
            elif i == n_rings - 1:
                t = pts[-1] - pts[-2]
            else:
                t = pts[i + 1] - pts[i - 1]
            lt = np.linalg.norm(t)
            tangents[i] = t / lt if lt > 1e-8 else np.array([0.0, 0.0, 1.0])

        normals = np.zeros_like(pts)
        binormals = np.zeros_like(pts)
        up = np.asarray(up_hint, dtype=np.float64)
        if abs(np.dot(up, tangents[0])) > 0.92:
            up = np.array([1.0, 0.0, 0.0])
        b0 = np.cross(tangents[0], up)
        b0 /= np.linalg.norm(b0)
        n0 = np.cross(b0, tangents[0])
        normals[0] = n0
        binormals[0] = b0

        for i in range(1, n_rings):
            n_prev = normals[i - 1]
            t_cur = tangents[i]
            n_cur = n_prev - np.dot(n_prev, t_cur) * t_cur
            ln = np.linalg.norm(n_cur)
            if ln < 1e-6:
                n_cur = normals[i - 1]
            else:
                n_cur /= ln
            normals[i] = n_cur
            binormals[i] = np.cross(t_cur, n_cur)

        ring_pts, ring_rads, ring_t, ring_n, ring_b, ring_s = [], [], [], [], [], []

        if cap_start and (rads[0, 0] > 1e-4 or rads[0, 1] > 1e-4):
            cap_len = 0.55 * float(np.mean(rads[0]))
            for k in range(4, 0, -1):
                ang = (k / 4.0) * (0.5 * math.pi)
                ring_pts.append(pts[0] - tangents[0] * (math.sin(ang) * cap_len))
                ring_rads.append(rads[0] * max(0.02, math.cos(ang)))
                ring_t.append(tangents[0]); ring_n.append(normals[0]); ring_b.append(binormals[0])
                ring_s.append(0.0)

        for i in range(n_rings):
            ring_pts.append(pts[i])
            ring_rads.append(rads[i])
            ring_t.append(tangents[i]); ring_n.append(normals[i]); ring_b.append(binormals[i])
            ring_s.append(i / max(1, n_rings - 1))

        if cap_end and (rads[-1, 0] > 1e-4 or rads[-1, 1] > 1e-4):
            cap_len = 0.55 * float(np.mean(rads[-1]))
            for k in range(1, 5):
                ang = (k / 4.0) * (0.5 * math.pi)
                ring_pts.append(pts[-1] + tangents[-1] * (math.sin(ang) * cap_len))
                ring_rads.append(rads[-1] * max(0.02, math.cos(ang)))
                ring_t.append(tangents[-1]); ring_n.append(normals[i]); ring_b.append(binormals[i])
                ring_s.append(1.0)

        nv = len(ring_pts)
        us = np.linspace(0.0, 2.0 * math.pi, nu, endpoint=False)
        P = np.zeros((nu, nv, 3), dtype=np.float64)
        N = np.zeros((nu, nv, 3), dtype=np.float64)
        s_arr = np.asarray(ring_s, dtype=np.float64)

        for iv in range(nv):
            c = ring_pts[iv]
            rx, ry = max(1e-4, ring_rads[iv][0]), max(1e-4, ring_rads[iv][1])
            nn, bb, tt = ring_n[iv], ring_b[iv], ring_t[iv]
            for iu, u in enumerate(us):
                cu, su = math.cos(u), math.sin(u)
                P[iu, iv] = c + nn * (rx * cu) + bb * (ry * su)
                out_n = nn * (cu / rx) + bb * (su / ry)
                if iv == 0 and cap_start:
                    out_n = -tt
                elif iv == nv - 1 and cap_end:
                    out_n = tt
                ln = np.linalg.norm(out_n)
                N[iu, iv] = out_n / ln if ln > 1e-8 else nn

        def w_adapter(p, u01, v01):
            idx_f = v01 * (nv - 1)
            i0 = min(nv - 1, int(idx_f))
            return weight_fn(p, u01, float(s_arr[i0]))

        self.add_grid(P, N, mat_id, w_adapter, shaded=shaded, shade_scale=shade_scale, wrap_u=True)


def rot_x(deg):
    a = math.radians(deg); c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]], dtype=np.float64)


def rot_y(deg):
    a = math.radians(deg); c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], dtype=np.float64)


def rot_z(deg):
    a = math.radians(deg); c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], dtype=np.float64)


def head_surface_point(x, z, head_center, head_radii, lift=0.006):
    cx, cy, cz = head_center
    rx, ry, rz = head_radii
    dx = (x - cx) / rx
    dz = (z - cz) / rz
    r2 = dx * dx + dz * dz
    if r2 > 0.96:
        sc = math.sqrt(0.96 / r2)
        dx *= sc; dz *= sc
        x = cx + dx * rx
        z = cz + dz * rz
        r2 = 0.96
    dy = -math.sqrt(max(0.0, 1.0 - r2))
    p = np.array([x, cy + dy * ry, z], dtype=np.float64)
    n = np.array([dx / rx, dy / ry, dz / rz], dtype=np.float64)
    n /= np.linalg.norm(n)
    return p + n * lift, n


def add_face_disc(mb, cx, cz, rx, rz, mat_id, bone_name, head_center, head_radii,
                  lift=0.0065, tilt_deg=0.0, nu=24, nr=4, shaded=False, upper_cut=None):
    ang = math.radians(tilt_deg)
    ca, sa = math.cos(ang), math.sin(ang)
    us = np.linspace(0.0, 2.0 * math.pi, nu, endpoint=False)
    rs = np.linspace(0.02, 1.0, nr)
    P = np.zeros((nu, nr, 3), dtype=np.float64)
    N = np.zeros((nu, nr, 3), dtype=np.float64)
    for iu, u in enumerate(us):
        cu, su = math.cos(u), math.sin(u)
        for ir, r in enumerate(rs):
            lx = r * rx * cu
            lz = r * rz * su
            if upper_cut is not None:
                lim = upper_cut(lx, lz)
                if lz > lim:
                    lz = lim
            gx = cx + lx * ca - lz * sa
            gz = cz + lx * sa + lz * ca
            dome = lift + 0.0020 * (1.0 - r * r)
            p, n = head_surface_point(gx, gz, head_center, head_radii, lift=dome)
            P[iu, ir] = p
            N[iu, ir] = n
    mb.add_grid(P, N, mat_id, lambda p, u, v: {bone_name: 1.0}, shaded=shaded, wrap_u=True)


def add_face_stroke(mb, pts_xz, half_widths, mat_id, bone_name, head_center, head_radii, lift=0.0085, nu=12, shaded=False):
    centers, rads = [], []
    for (x, z), hw in zip(pts_xz, half_widths):
        p, _ = head_surface_point(x, z, head_center, head_radii, lift=lift)
        centers.append(p)
        rads.append((hw, hw * 0.65))
    mb.add_swept_tube(
        centers, rads, mat_id,
        lambda p, u, s: {bone_name: 1.0},
        nu=nu, cap_start=True, cap_end=True, shaded=shaded, up_hint=(0.0, -1.0, 0.0)
    )


def shift_upper_body_down(mb, bones, invs, clips, dz=-0.074, skip_bones=('leg.L', 'leg.R')):
    """
    Uniformly shifts all existing upper-body mesh vertices AND all non-leg bone world pivots by dz.
    Preserves (vertex - pivot) == const for every upper bone (including eyes_* and mouth_*),
    guaranteeing zero facial/pose drift while shortening exposed leg height underneath!
    """
    mb.verts = [
        (v[0], v[1], v[2] + dz, v[3], v[4], v[5], v[6], v[7], v[8], v[9], v[10], v[11], v[12])
        for v in mb.verts
    ]
    for bi, bname in enumerate(bones):
        if bname in skip_bones:
            continue
        inv = np.asarray(invs[bi], dtype=np.float64).reshape(3, 4)
        R_T = inv[:, :3]
        old_pivot = -(R_T.T @ inv[:, 3])
        new_p = old_pivot + np.array([0.0, 0.0, dz], dtype=np.float64)
        new_inv_t = -(R_T @ new_p)
        invs[bi] = tuple(float(x) for x in np.column_stack([R_T, new_inv_t]).reshape(12))
        for cl in clips:
            cl['data'][:, bi, 2] += np.float32(dz)


def add_short_sanrio_legs(mb, leg_mat):
    """
    Short, stubby, cute Sanrio figure legs/feet (56% shorter than before) with a clean center gap!
    """
    for side, bname in [(+1.0, 'leg.L'), (-1.0, 'leg.R')]:
        leg_pts = [
            (side * 0.064,  0.002, 0.084),
            (side * 0.065, -0.003, 0.056),
            (side * 0.066, -0.008, 0.030),
            (side * 0.066, -0.011, 0.014),
        ]
        leg_rads = [
            (0.043, 0.045),
            (0.042, 0.045),
            (0.040, 0.045),
            (0.032, 0.037),
        ]
        def leg_w(p, u, s, bn=bname):
            wh = max(0.0, (0.30 - s) / 0.30) * 0.40
            return {bn: 1.0 - wh, 'hips': wh}
        mb.add_swept_tube(leg_pts, leg_rads, leg_mat, leg_w, nu=22, cap_start=True, cap_end=True, shaded=True)


def add_slim_sanrio_body(mb, body_mat, leg_arm_mat=None):
    """
    Petite, slim Sanrio figure upper torso & dainty arms (legs are added after upper-body Z-lowering).
    """
    if leg_arm_mat is None:
        leg_arm_mat = body_mat

    # 1. Slim petite Sanrio doll torso (pre-shift Z = 0.132 .. 0.435 -> post-shift Z = 0.058 .. 0.361)
    nz = 26
    nu = 38
    zs = np.linspace(0.132, 0.435, nz)
    us = np.linspace(0.0, 2.0 * math.pi, nu, endpoint=False)
    P = np.zeros((nu, nz, 3), dtype=np.float64)
    N = np.zeros((nu, nz, 3), dtype=np.float64)

    def torso_profile(t):
        if t < 0.22:
            s = math.sin((t / 0.22) * 0.5 * math.pi)
            rx = 0.154 * max(0.03, s)
            ry = 0.136 * max(0.03, s)
        else:
            u = (t - 0.22) / 0.78
            taper = 1.0 - 0.34 * (u ** 1.18)
            rx = 0.154 * taper
            ry = 0.136 * taper
        cy = 0.006 * (1.0 - t)
        return max(0.005, rx), max(0.005, ry), cy

    profs = [torso_profile(i / (nz - 1)) for i in range(nz)]
    for iv, z in enumerate(zs):
        rx, ry, cy = profs[iv]
        iv0 = max(0, iv - 1); iv1 = min(nz - 1, iv + 1)
        dr = ((profs[iv1][0] - profs[iv0][0]) / max(1e-5, zs[iv1] - zs[iv0]))
        for iu, u in enumerate(us):
            cu, su = math.cos(u), math.sin(u)
            P[iu, iv] = np.array([rx * cu, cy + ry * su, z])
            if iv == 0:
                n = np.array([0.12 * cu, 0.12 * su, -1.0])
            else:
                n = np.array([cu / rx, su / ry, -dr / max(0.04, rx)])
            N[iu, iv] = n / np.linalg.norm(n)

    def torso_weights(p, u01, v01):
        z = p[2]
        w_hips = max(0.0, min(1.0, (0.245 - z) / 0.095))
        w_neck = max(0.0, min(1.0, (z - 0.385) / 0.060))
        mid = max(0.0, 1.0 - w_hips - w_neck)
        t_chest = max(0.0, min(1.0, (z - 0.245) / 0.115))
        return {'hips': w_hips, 'spine': mid * (1.0 - t_chest), 'chest': mid * t_chest, 'neck': w_neck}

    mb.add_grid(P, N, body_mat, torso_weights, shaded=True, wrap_u=True)

    # 2. Dainty slender Sanrio paws/arms attached at slim shoulders (±0.142, -0.012, 0.372)
    for side, bname in [(+1.0, 'arm.L'), (-1.0, 'arm.R')]:
        arm_pts = [
            (side * 0.128, -0.008, 0.372),
            (side * 0.162, -0.018, 0.346),
            (side * 0.194, -0.028, 0.312),
            (side * 0.218, -0.036, 0.278),
        ]
        arm_rads = [
            (0.036, 0.035),
            (0.038, 0.037),
            (0.037, 0.036),
            (0.032, 0.031),
        ]
        def arm_w(p, u, s, bn=bname):
            wc = max(0.0, (0.28 - s) / 0.28) * 0.40
            return {bn: 1.0 - wc, 'chest': wc}
        mb.add_swept_tube(arm_pts, arm_rads, leg_arm_mat, arm_w, nu=20, cap_start=True, cap_end=True, shaded=True)


def add_rolled_hood(mb, head_center, inner_radii, outer_radii, opening_fn, mat_id, weight_fn, n_theta=96, n_rings=34):
    cx, cy, cz = head_center
    irx, iry, irz = inner_radii
    orx, ory, orz = outer_radii

    thetas = np.linspace(0.0, 2.0 * math.pi, n_theta, endpoint=False)
    rim_dirs = np.zeros((n_theta, 3), dtype=np.float64)
    for it, th in enumerate(thetas):
        ox, oz = opening_fn(th)
        ux = max(-0.94, min(0.94, (ox - cx) / orx))
        uz = max(-0.94, min(0.94, (oz - cz) / orz))
        r2 = ux * ux + uz * uz
        if r2 > 0.92:
            sc = math.sqrt(0.92 / r2)
            ux *= sc; uz *= sc; r2 = 0.92
        uy = -math.sqrt(max(0.01, 1.0 - r2))
        d = np.array([ux, uy, uz], dtype=np.float64)
        rim_dirs[it] = d / np.linalg.norm(d)

    back_pole = np.array([0.0, 1.0, 0.0], dtype=np.float64)
    P = np.zeros((n_theta, n_rings, 3), dtype=np.float64)
    N = np.zeros((n_theta, n_rings, 3), dtype=np.float64)

    for it in range(n_theta):
        d0 = rim_dirs[it]
        cos_ang = max(-0.9999, min(0.9999, float(np.dot(d0, back_pole))))
        omega = math.acos(cos_ang)
        sin_om = max(1e-6, math.sin(omega))

        def slerp_to_back(frac):
            if frac <= 0.0:
                return d0
            if frac >= 1.0:
                return back_pole * 0.999 + d0 * 0.001
            a = math.sin((1.0 - frac) * omega) / sin_om
            b = math.sin(frac * omega) / sin_om
            v = a * d0 + b * back_pole
            return v / np.linalg.norm(v)

        for ir in range(n_rings):
            if ir == 0:
                d = slerp_to_back(-0.012)
                rx, ry, rz = irx * 0.985, iry * 0.985, irz * 0.985
            elif ir == 1:
                d = slerp_to_back(-0.008)
                rx, ry, rz = (irx + orx) * 0.5, (iry + ory) * 0.5, (irz + orz) * 0.5
            elif ir == 2:
                d = slerp_to_back(0.008)
                rx, ry, rz = orx * 1.010, ory * 1.010, orz * 1.010
            else:
                frac = min(0.996, ((ir - 2) / float(n_rings - 3)) ** 1.05)
                d = slerp_to_back(frac)
                rx, ry, rz = orx, ory, orz
            P[it, ir] = np.array([cx + rx * d[0], cy + ry * d[1], cz + rz * d[2]])

    for it in range(n_theta):
        it_p = (it - 1) % n_theta
        it_n = (it + 1) % n_theta
        for ir in range(n_rings):
            ir_p = max(0, ir - 1)
            ir_n = min(n_rings - 1, ir + 1)
            du = P[it_n, ir] - P[it_p, ir]
            dv = P[it, ir_n] - P[it, ir_p]
            n = np.cross(du, dv)
            out_vec = P[it, ir] - np.array(head_center)
            if ir == 0:
                out_vec = -out_vec * 0.2 + np.array([0.0, -1.0, 0.0]) * 0.8
            if np.dot(n, out_vec) < 0.0:
                n = -n
            ln = np.linalg.norm(n)
            N[it, ir] = n / ln if ln > 1e-8 else np.array([0.0, 1.0, 0.0])

    mb.add_grid(P, N, mat_id, weight_fn, shaded=True, wrap_u=True)

    # Seal back pole cleanly
    pole_p = np.array([cx, cy + ory, cz], dtype=np.float64)
    pole_n = np.array([0.0, 1.0, 0.0], dtype=np.float64)
    pole_idx = mb.add_vert(pole_p, pole_n, mat_id, weight_fn(pole_p, 0.5, 1.0), shaded=True)
    ring_verts = []
    for it in range(n_theta):
        rp = P[it, n_rings - 1]
        rn = N[it, n_rings - 1]
        ring_verts.append(mb.add_vert(rp, rn, mat_id, weight_fn(rp, it / float(n_theta), 1.0), shaded=True))
    for it in range(n_theta):
        it1 = (it + 1) % n_theta
        pa = P[it, n_rings - 1]
        pb = P[it1, n_rings - 1]
        cr = np.cross(pb - pa, pole_p - pa)
        if np.dot(cr, pole_n) >= 0.0:
            mb.add_tri(ring_verts[it], ring_verts[it1], pole_idx)
        else:
            mb.add_tri(ring_verts[it1], ring_verts[it], pole_idx)


def write_cat3_bin(out_path, bone_names, invs, mb, clips):
    buf = bytearray()
    buf.extend(b'CAT3')
    vert_cnt = len(mb.verts)
    tri_cnt = len(mb.tris)
    bone_cnt = len(bone_names)
    buf.extend(struct.pack('<iii', bone_cnt, vert_cnt, tri_cnt))

    for bn, inv in zip(bone_names, invs):
        b_ascii = bn.encode('ascii')
        buf.append(len(b_ascii))
        buf.extend(b_ascii)
        buf.extend(struct.pack('<12f', *inv))

    v_arr = np.asarray(mb.verts, dtype='<f4')
    assert v_arr.shape == (vert_cnt, 13)
    buf.extend(v_arr.tobytes())

    b_arr = np.asarray(mb.bones, dtype=np.uint8)
    assert b_arr.shape == (vert_cnt, 4)
    buf.extend(b_arr.tobytes())

    t_arr = np.asarray(mb.tris, dtype='<i4')
    assert t_arr.shape == (tri_cnt,)
    buf.extend(t_arr.tobytes())

    buf.extend(struct.pack('<i', len(clips)))
    for cl in clips:
        c_ascii = cl['name'].encode('ascii')
        buf.append(len(c_ascii))
        buf.extend(c_ascii)
        buf.extend(struct.pack('<iBfHB', cl['count'], int(cl['loop']), float(cl['seconds']), int(cl['frames']), int(cl['fps'])))
        d_arr = np.asarray(cl['data'], dtype='<f4')
        assert d_arr.shape == (cl['count'], bone_cnt, 10)
        buf.extend(d_arr.tobytes())

    comp = zlib.compressobj(level=9, method=zlib.DEFLATED, wbits=-15)
    packed = comp.compress(bytes(buf)) + comp.flush()
    with open(out_path, 'wb') as f:
        f.write(packed)
    print(f"Wrote {os.path.basename(out_path)}: bones={bone_cnt}, verts={vert_cnt:,}, tris={tri_cnt//3:,}, clips={len(clips)}, raw={len(buf):,} B -> packed={len(packed):,} B")


# ==============================================================================
# 1. BUILD SLIM SANRIO KUROMI (kuromi3d.bin)
# ==============================================================================
def build_kuromi():
    src_bones, src_invs, src_clips = load_raw_cat3('hachiware3d')
    mom_bones, _, mom_clips = load_raw_cat3('momonga3d')
    usa_bones, _, usa_clips = load_raw_cat3('usagi3d')

    bones = list(src_bones) + ['eyes_nose', 'mouth_grin']
    eyes_def_i = src_bones.index('eyes_def')
    mouth_def_i = src_bones.index('mouth_def')
    invs = list(src_invs) + [src_invs[eyes_def_i], src_invs[mouth_def_i]]

    M_WHITE = 0      # FixedCoat.Base = #FFFCF9
    M_HOOD  = 1      # FixedCoat.Eye  = #2A2430
    M_SHINE = 5      # #FFFFFF
    M_INK   = 6      # #372218
    M_BLUSH = 7      # #FAC8D0
    M_PINK  = 14     # #F79AC1
    M_MOUTH = 15     # #F586A7

    mb = MeshBuilder(bones)

    # 1. Slim petite Sanrio figure body!
    add_slim_sanrio_body(mb, body_mat=M_WHITE, leg_arm_mat=M_WHITE)

    # 2. Compact, sleek Sanrio oval head
    HEAD_C = (0.0, -0.005, 0.628)
    HEAD_R_IN = (0.316, 0.272, 0.252)
    HEAD_R_OUT = (0.333, 0.288, 0.268)

    def head_w(p, u, v):
        wn = max(0.0, (0.425 - p[2]) / 0.07) * 0.35
        return {'head': 1.0 - wn, 'neck': wn}

    mb.add_ellipsoid(HEAD_C, HEAD_R_IN, M_WHITE, head_w, nu=48, nv=32, shaded=True, shade_scale=0.75)

    # 3. Sleek Black Jester Hood with sharp V-shaped widow's-peak
    def kuromi_opening(theta):
        ct, st = math.cos(theta), math.sin(theta)
        x = 0.236 * ct
        if st >= 0.0:
            base_z = 0.576 + 0.148 * (st ** 0.80)
            v_dip = 0.068 * (max(0.0, 1.0 - abs(x) / 0.098) ** 1.35) * (st ** 1.4)
            z = base_z - v_dip
        else:
            z = 0.576 - 0.124 * ((-st) ** 0.88)
        return x, z

    add_rolled_hood(mb, HEAD_C, HEAD_R_IN, HEAD_R_OUT, kuromi_opening, M_HOOD, head_w, n_theta=96, n_rings=34)

    # 4. 3D Relief Pastel-Pink Skull Emblem on Forehead
    add_face_disc(mb, 0.0, 0.778, 0.058, 0.045, M_PINK, 'head', HEAD_C, HEAD_R_OUT, lift=0.0085, nu=30, nr=5, shaded=True)
    add_face_disc(mb, 0.0, 0.733, 0.031, 0.019, M_PINK, 'head', HEAD_C, HEAD_R_OUT, lift=0.0080, nu=22, nr=4, shaded=True)
    add_face_disc(mb, +0.021, 0.773, 0.012, 0.0155, M_INK, 'head', HEAD_C, HEAD_R_OUT, lift=0.0125, tilt_deg=-20.0, nu=18, nr=3, shaded=False)
    add_face_disc(mb, -0.021, 0.773, 0.012, 0.0155, M_INK, 'head', HEAD_C, HEAD_R_OUT, lift=0.0125, tilt_deg=+20.0, nu=18, nr=3, shaded=False)
    for tx in (-0.010, +0.010):
        add_face_stroke(mb, [(tx, 0.718), (tx, 0.732)], [0.0028, 0.0028], M_INK, 'head', HEAD_C, HEAD_R_OUT, lift=0.012, nu=8, shaded=False)

    # 5. Sleek Jester Hat Ear Cones + Round Pom-Pom Spheres (ear.L, ear.R)
    for side, eb in [(+1.0, 'ear.L'), (-1.0, 'ear.R')]:
        cone_pts = [
            (side * 0.145, +0.008, 0.778),
            (side * 0.192, +0.015, 0.845),
            (side * 0.240, +0.024, 0.914),
            (side * 0.286, +0.034, 0.980),
            (side * 0.324, +0.044, 1.036),
            (side * 0.346, +0.050, 1.070),
        ]
        cone_rads = [
            (0.095, 0.088),
            (0.080, 0.074),
            (0.062, 0.058),
            (0.044, 0.042),
            (0.029, 0.028),
            (0.018, 0.018),
        ]
        def ear_w(p, u, s, ebone=eb):
            wh = max(0.0, (0.26 - s) / 0.26) * 0.70
            return {ebone: 1.0 - wh, 'head': wh}
        mb.add_swept_tube(cone_pts, cone_rads, M_HOOD, ear_w, nu=26, cap_start=True, cap_end=True, shaded=True)

        pom_c = (side * 0.360, +0.055, 1.092)
        mb.add_ellipsoid(pom_c, (0.056, 0.056, 0.056), M_HOOD, lambda p, u, v, ebone=eb: {ebone: 1.0}, nu=24, nv=16, shaded=True, shade_scale=1.15)

    # 6. Dainty 6-Pointed Jester Collar tailored to the slim neck & shoulders!
    collar_angles_deg = [-120.0, -60.0, -176.0, -4.0, +54.0, +126.0]
    mb.add_ellipsoid((0.0, 0.002, 0.402), (0.136, 0.126, 0.024), M_HOOD,
                     lambda p, u, v: {'neck': 0.55, 'chest': 0.45}, nu=32, nv=12, shaded=True)
    for ang_deg in collar_angles_deg:
        rad = math.radians(ang_deg)
        dx, dy = math.cos(rad), math.sin(rad)
        petal_pts = [
            (dx * 0.105, 0.002 + dy * 0.098, 0.404),
            (dx * 0.150, 0.002 + dy * 0.140, 0.382),
            (dx * 0.190, 0.002 + dy * 0.178, 0.356),
            (dx * 0.220, 0.002 + dy * 0.205, 0.332),
        ]
        petal_rads = [
            (0.014, 0.058),
            (0.012, 0.040),
            (0.010, 0.022),
            (0.007, 0.008),
        ]
        mb.add_swept_tube(
            petal_pts, petal_rads, M_HOOD,
            lambda p, u, s: {'chest': 0.65, 'neck': 0.35},
            nu=16, cap_start=True, cap_end=True, shaded=True, up_hint=(0.0, 0.0, 1.0)
        )
        tip_c = (dx * 0.232, 0.002 + dy * 0.216, 0.325)
        mb.add_ellipsoid(tip_c, (0.020, 0.020, 0.020), M_PINK,
                         lambda p, u, v: {'chest': 0.70, 'neck': 0.30}, nu=16, nv=12, shaded=True)

    # 7. Sleek Articulated Black Imp Tail starting cleanly at the back of her slim hip!
    tail_pts = [
        (0.000, 0.125, 0.192),
        (0.032, 0.195, 0.212),
        (0.068, 0.258, 0.244),
        (0.104, 0.302, 0.286),
        (0.136, 0.334, 0.336),
        (0.160, 0.354, 0.382),
    ]
    tail_rads = [
        (0.019, 0.019),
        (0.018, 0.018),
        (0.016, 0.016),
        (0.015, 0.015),
        (0.014, 0.014),
        (0.012, 0.012),
    ]
    def tail_w(p, u, s):
        if s < 0.35:
            t = s / 0.35
            return {'hips': (1.0 - t) * 0.35, 'tail1': 1.0 - (1.0 - t) * 0.35 - t * 0.35, 'tail2': t * 0.35}
        elif s < 0.70:
            t = (s - 0.35) / 0.35
            return {'tail1': (1.0 - t) * 0.35, 'tail2': 0.65, 'tail3': t * 0.35}
        else:
            t = (s - 0.70) / 0.30
            return {'tail2': (1.0 - t) * 0.35, 'tail3': 0.65 + t * 0.35}
    mb.add_swept_tube(tail_pts, tail_rads, M_HOOD, tail_w, nu=16, cap_start=True, cap_end=True, shaded=True)

    spade_pts = [
        (0.154, 0.348, 0.372),
        (0.166, 0.358, 0.395),
        (0.178, 0.368, 0.420),
        (0.188, 0.376, 0.444),
        (0.196, 0.382, 0.466),
    ]
    spade_rads = [
        (0.012, 0.012),
        (0.038, 0.040),
        (0.028, 0.030),
        (0.015, 0.016),
        (0.004, 0.004),
    ]
    mb.add_swept_tube(spade_pts, spade_rads, M_HOOD, lambda p, u, s: {'tail3': 1.0},
                      nu=18, cap_start=True, cap_end=True, shaded=True, up_hint=(0.6, 0.8, 0.0))

    # 8. Blush + Pink Oval Nose
    for side in (+1.0, -1.0):
        add_face_disc(mb, side * 0.182, 0.544, 0.030, 0.016, M_BLUSH, 'head', HEAD_C, HEAD_R_IN, lift=0.005, nu=20, nr=3, shaded=False)
    add_face_disc(mb, 0.0, 0.560, 0.019, 0.013, M_PINK, 'eyes_nose', HEAD_C, HEAD_R_IN, lift=0.0085, nu=22, nr=4, shaded=False)

    # 9. Kuromi's 5 Animated Eye Expressions
    for side in (+1.0, -1.0):
        ex, ez = side * 0.120, 0.588
        def cheeky_cut(lx, lz, s=side):
            return 0.024 + 0.42 * (lx * s)
        add_face_disc(mb, ex, ez, 0.030, 0.042, M_INK, 'eyes_def', HEAD_C, HEAD_R_IN,
                      lift=0.0065, nu=28, nr=5, shaded=False, upper_cut=cheeky_cut)
        lash_pts = [
            (side * 0.092, 0.598),
            (side * 0.120, 0.612),
            (side * 0.148, 0.625),
            (side * 0.164, 0.638),
        ]
        add_face_stroke(mb, lash_pts, [0.0048, 0.0058, 0.0058, 0.0036], M_INK, 'eyes_def', HEAD_C, HEAD_R_IN, lift=0.0085, nu=10, shaded=False)
        add_face_stroke(mb, [(side * 0.145, 0.602), (side * 0.162, 0.611)], [0.0042, 0.0028], M_INK, 'eyes_def', HEAD_C, HEAD_R_IN, lift=0.0085, nu=8, shaded=False)
        add_face_disc(mb, side * 0.111, 0.595, 0.0088, 0.0105, M_SHINE, 'eyes_def', HEAD_C, HEAD_R_IN, lift=0.0095, nu=16, nr=3, shaded=False)

    for side in (+1.0, -1.0):
        ex, ez = side * 0.120, 0.590
        add_face_disc(mb, ex, ez, 0.032, 0.044, M_INK, 'eyes_sparkle', HEAD_C, HEAD_R_IN, lift=0.0065, nu=28, nr=5, shaded=False)
        add_face_stroke(mb, [(side * 0.092, 0.604), (side * 0.124, 0.620), (side * 0.164, 0.640)], [0.0048, 0.0058, 0.0036],
                        M_INK, 'eyes_sparkle', HEAD_C, HEAD_R_IN, lift=0.0085, nu=10, shaded=False)
        add_face_disc(mb, side * 0.111, 0.602, 0.0115, 0.013, M_SHINE, 'eyes_sparkle', HEAD_C, HEAD_R_IN, lift=0.0098, nu=16, nr=3, shaded=False)
        add_face_disc(mb, side * 0.130, 0.576, 0.0058, 0.0065, M_SHINE, 'eyes_sparkle', HEAD_C, HEAD_R_IN, lift=0.0098, nu=14, nr=2, shaded=False)

    for side in (+1.0, -1.0):
        arc = [
            (side * 0.092, 0.580),
            (side * 0.108, 0.598),
            (side * 0.124, 0.603),
            (side * 0.140, 0.595),
            (side * 0.154, 0.582),
        ]
        add_face_stroke(mb, arc, [0.0048, 0.0062, 0.0066, 0.0062, 0.0044], M_INK, 'eyes_happy', HEAD_C, HEAD_R_IN, lift=0.0085, nu=10, shaded=False)
        add_face_stroke(mb, [(side * 0.147, 0.591), (side * 0.164, 0.604)], [0.0040, 0.0028], M_INK, 'eyes_happy', HEAD_C, HEAD_R_IN, lift=0.0085, nu=8, shaded=False)

    for side in (+1.0, -1.0):
        ex, ez = side * 0.120, 0.586
        add_face_disc(mb, ex, ez, 0.030, 0.040, M_INK, 'eyes_worried', HEAD_C, HEAD_R_IN, lift=0.0065, nu=26, nr=4, shaded=False)
        add_face_stroke(mb, [(side * 0.094, 0.626), (side * 0.125, 0.616), (side * 0.155, 0.610)],
                        [0.0048, 0.0048, 0.0040], M_INK, 'eyes_worried', HEAD_C, HEAD_R_IN, lift=0.009, nu=9, shaded=False)
        add_face_disc(mb, side * 0.110, 0.596, 0.0098, 0.0115, M_SHINE, 'eyes_worried', HEAD_C, HEAD_R_IN, lift=0.0098, nu=14, nr=2, shaded=False)
        add_face_disc(mb, side * 0.130, 0.560, 0.0088, 0.0062, M_SHINE, 'eyes_worried', HEAD_C, HEAD_R_IN, lift=0.0098, nu=14, nr=2, shaded=False)

    for side in (+1.0, -1.0):
        arc = [
            (side * 0.094, 0.592),
            (side * 0.110, 0.579),
            (side * 0.126, 0.576),
            (side * 0.142, 0.582),
            (side * 0.158, 0.595),
        ]
        add_face_stroke(mb, arc, [0.0044, 0.0060, 0.0064, 0.0060, 0.0040], M_INK, 'eyes_shut', HEAD_C, HEAD_R_IN, lift=0.0085, nu=10, shaded=False)

    # 10. Kuromi's 4 Mouth Expressions
    smirk = [(-0.031, 0.522), (-0.014, 0.514), (+0.005, 0.514), (+0.024, 0.521), (+0.038, 0.533)]
    add_face_stroke(mb, smirk, [0.0042, 0.0050, 0.0052, 0.0050, 0.0038], M_INK, 'mouth_def', HEAD_C, HEAD_R_IN, lift=0.0085, nu=10, shaded=False)

    calm_m = [(-0.021, 0.520), (0.0, 0.515), (+0.021, 0.520)]
    add_face_stroke(mb, calm_m, [0.0040, 0.0046, 0.0040], M_INK, 'mouth_closed', HEAD_C, HEAD_R_IN, lift=0.0085, nu=9, shaded=False)

    wob = [(-0.033, 0.514), (-0.016, 0.523), (0.0, 0.515), (+0.016, 0.523), (+0.033, 0.514)]
    add_face_stroke(mb, wob, [0.0040, 0.0048, 0.0048, 0.0048, 0.0040], M_INK, 'mouth_wobble', HEAD_C, HEAD_R_IN, lift=0.0085, nu=9, shaded=False)

    add_face_disc(mb, 0.0, 0.517, 0.033, 0.019, M_INK, 'mouth_grin', HEAD_C, HEAD_R_IN, lift=0.0062, nu=22, nr=4, shaded=False,
                  upper_cut=lambda lx, lz: 0.007)
    add_face_disc(mb, 0.0, 0.514, 0.027, 0.014, M_MOUTH, 'mouth_grin', HEAD_C, HEAD_R_IN, lift=0.0076, nu=20, nr=3, shaded=False,
                  upper_cut=lambda lx, lz: 0.0045)
    add_face_disc(mb, +0.0165, 0.520, 0.0058, 0.0058, M_SHINE, 'mouth_grin', HEAD_C, HEAD_R_IN, lift=0.0092, nu=12, nr=2, shaded=False)

    # 11. Build 36 Animation Clips & retarget limb/tail/ear pivots to match slim Sanrio proportions!
    grin_clips = {'run', 'tap_l', 'tap_r', 'both', 'meow', 'pounce', 'leap', 'tail'}
    out_clips = []
    for cl in src_clips:
        cnt = cl['count']
        new_d = np.zeros((cnt, len(bones), 10), dtype=np.float32)
        new_d[:, :len(src_bones), :] = cl['data']
        new_d[:, -2, :7] = cl['data'][:, eyes_def_i, :7]
        new_d[:, -2, 7:10] = 1.0
        new_d[:, -1, :7] = cl['data'][:, mouth_def_i, :7]
        if cl['name'] in grin_clips:
            new_d[:, -1, 7:10] = cl['data'][:, mouth_def_i, 7:10]
            new_d[:, mouth_def_i, 7:10] = 0.0
        else:
            new_d[:, -1, 7:10] = 0.0
        out_clips.append({
            'name': cl['name'], 'count': cnt, 'loop': cl['loop'],
            'seconds': cl['seconds'], 'frames': cl['frames'], 'fps': cl['fps'], 'data': new_d
        })

    idle_ref = out_clips[0]['data'][0].copy()
    mom_map = {b: i for i, b in enumerate(mom_bones)}
    src_map = {b: i for i, b in enumerate(bones)}
    idle_clip_data = out_clips[0]['data']

    for mc in mom_clips:
        if mc['name'] == 'iyada':
            cnt = mc['count']
            nd = np.tile(idle_ref[None, :, :], (cnt, 1, 1))
            for bname in ['hips', 'leg.L', 'leg.R', 'spine', 'chest', 'neck', 'head', 'ear.L', 'ear.R', 'arm.L', 'arm.R']:
                nd[:, src_map[bname], :] = mc['data'][:, mom_map[bname], :]
            for f in range(cnt):
                fi = (f * 3) % len(idle_clip_data)
                for tb in ['tail1', 'tail2', 'tail3']:
                    nd[f, src_map[tb], :] = idle_clip_data[fi, src_map[tb], :]
            nd[:, src_map['eyes_def'], :7] = mc['data'][:, mom_map['eyes_def'], :7]
            nd[:, src_map['eyes_def'], 7:10] = 1.0
            nd[:, src_map['eyes_nose'], :7] = mc['data'][:, mom_map['eyes_def'], :7]
            nd[:, src_map['eyes_nose'], 7:10] = 1.0
            nd[:, src_map['mouth_def'], 7:10] = 0.0
            nd[:, src_map['mouth_grin'], :7] = mc['data'][:, mom_map['mouth_def'], :7]
            nd[:, src_map['mouth_grin'], 7:10] = 1.0
            out_clips.append({
                'name': 'iyada', 'count': cnt, 'loop': mc['loop'],
                'seconds': mc['seconds'], 'frames': mc['frames'], 'fps': mc['fps'], 'data': nd
            })
        elif mc['name'] in ('please', 'cry'):
            cnt = mc['count']
            nd = np.tile(idle_ref[None, :, :], (cnt, 1, 1))
            for bname in ['hips', 'leg.L', 'leg.R', 'spine', 'chest', 'neck', 'head', 'ear.L', 'ear.R']:
                nd[:, src_map[bname], :] = mc['data'][:, mom_map[bname], :]
            both_cl = next(c for c in out_clips if c['name'] == 'both')['data']
            mid_both = len(both_cl) // 2
            for f in range(cnt):
                env = math.sin(min(1.0, min(f, cnt - 1 - f) / max(1.0, cnt * 0.18)) * 0.5 * math.pi)
                wob = 0.020 * math.sin(f * 0.45) * env
                for ab in ['arm.L', 'arm.R']:
                    ai = src_map[ab]
                    nd[f, ai, :7] = (1.0 - env) * idle_ref[ai, :7] + env * both_cl[mid_both, ai, :7]
                    nd[f, ai, 2] += 0.045 * env + wob
                    q = nd[f, ai, 3:7]
                    qn = np.linalg.norm(q)
                    if qn > 1e-6:
                        nd[f, ai, 3:7] = q / qn
                    nd[f, ai, 7:10] = 1.0
                fi = (f * 2) % len(idle_clip_data)
                for tb in ['tail1', 'tail2', 'tail3']:
                    nd[f, src_map[tb], :] = idle_clip_data[fi, src_map[tb], :]
            nd[:, src_map['eyes_nose'], :7] = mc['data'][:, mom_map['eyes_def'], :7]
            nd[:, src_map['eyes_nose'], 7:10] = 1.0
            nd[:, src_map['eyes_def'], 7:10] = 0.0
            nd[:, src_map['mouth_def'], 7:10] = 0.0
            if mc['name'] == 'please':
                nd[:, src_map['eyes_happy'], :7] = mc['data'][:, mom_map['eyes_def'], :7]
                nd[:, src_map['eyes_happy'], 7:10] = 1.0
                nd[:, src_map['mouth_grin'], :7] = mc['data'][:, mom_map['mouth_def'], :7]
                nd[:, src_map['mouth_grin'], 7:10] = 1.0
            else:
                nd[:, src_map['eyes_worried'], :7] = mc['data'][:, mom_map['eyes_def'], :7]
                nd[:, src_map['eyes_worried'], 7:10] = 1.0
                nd[:, src_map['mouth_wobble'], :7] = mc['data'][:, mom_map['mouth_def'], :7]
                nd[:, src_map['mouth_wobble'], 7:10] = 1.0
            out_clips.append({
                'name': mc['name'], 'count': cnt, 'loop': mc['loop'],
                'seconds': mc['seconds'], 'frames': mc['frames'], 'fps': mc['fps'], 'data': nd
            })

    usa_map = {b: i for i, b in enumerate(usa_bones)}
    for uc in usa_clips:
        if uc['name'] == 'dance':
            cnt = uc['count']
            nd = np.tile(idle_ref[None, :, :], (cnt, 1, 1))
            for bname in ['hips', 'leg.L', 'leg.R', 'spine', 'chest', 'neck', 'head', 'arm.L', 'arm.R']:
                nd[:, src_map[bname], :] = uc['data'][:, usa_map[bname], :]
            for f in range(cnt):
                fi = (f * 3) % len(idle_clip_data)
                for tb in ['tail1', 'tail2', 'tail3']:
                    nd[f, src_map[tb], :] = idle_clip_data[fi, src_map[tb], :]
                dh = nd[f, src_map['head'], :3] - idle_ref[src_map['head'], :3]
                for eb in ['ear.L', 'ear.R']:
                    nd[f, src_map[eb], :3] = idle_ref[src_map[eb], :3] + dh
                    nd[f, src_map[eb], 3:7] = nd[f, src_map['head'], 3:7]
            nd[:, src_map['eyes_nose'], :7] = uc['data'][:, usa_map['eyes_def'], :7]
            nd[:, src_map['eyes_nose'], 7:10] = 1.0
            nd[:, src_map['eyes_def'], 7:10] = 0.0
            nd[:, src_map['eyes_sparkle'], :7] = uc['data'][:, usa_map['eyes_def'], :7]
            nd[:, src_map['eyes_sparkle'], 7:10] = 1.0
            nd[:, src_map['mouth_def'], 7:10] = 0.0
            nd[:, src_map['mouth_grin'], :7] = uc['data'][:, usa_map['mouth_pout'], :7]
            nd[:, src_map['mouth_grin'], 7:10] = 1.0
            out_clips.append({
                'name': 'dance', 'count': cnt, 'loop': uc['loop'],
                'seconds': uc['seconds'], 'frames': uc['frames'], 'fps': uc['fps'], 'data': nd
            })

    # Retarget limbs, ears, and tail pivots cleanly, then lower upper body onto short cute Sanrio legs!
    retarget_bone_pivot(bones, invs, out_clips, 'arm.L', (+0.142, -0.012, 0.372), motion_scale=0.70)
    retarget_bone_pivot(bones, invs, out_clips, 'arm.R', (-0.142, -0.012, 0.372), motion_scale=0.70)
    retarget_bone_pivot(bones, invs, out_clips, 'ear.L', (+0.168, +0.012, 0.785), motion_scale=0.88)
    retarget_bone_pivot(bones, invs, out_clips, 'ear.R', (-0.168, +0.012, 0.785), motion_scale=0.88)
    retarget_bone_pivot(bones, invs, out_clips, 'tail1', (0.000, +0.130, 0.192), motion_scale=0.80)
    retarget_bone_pivot(bones, invs, out_clips, 'tail2', (+0.068, +0.258, 0.244), motion_scale=0.80)
    retarget_bone_pivot(bones, invs, out_clips, 'tail3', (+0.136, +0.334, 0.336), motion_scale=0.80)

    shift_upper_body_down(mb, bones, invs, out_clips, dz=-0.074)
    add_short_sanrio_legs(mb, leg_mat=M_WHITE)
    retarget_bone_pivot(bones, invs, out_clips, 'leg.L', (+0.064, 0.000, 0.078), motion_scale=0.46)
    retarget_bone_pivot(bones, invs, out_clips, 'leg.R', (-0.064, 0.000, 0.078), motion_scale=0.46)

    write_cat3_bin(os.path.join(SCRATCH, 'kuromi3d.bin'), bones, invs, mb, out_clips)


# ==============================================================================
# 2. BUILD SLIM SANRIO MY MELODY (mymelody3d.bin)
# ==============================================================================
def build_mymelody():
    src_bones, src_invs, src_clips = load_raw_cat3('usagi3d')
    mom_bones, _, mom_clips = load_raw_cat3('momonga3d')

    bones = list(src_bones) + ['eyes_nose']
    eyes_def_i = src_bones.index('eyes_def')
    invs = list(src_invs) + [src_invs[eyes_def_i]]

    M_PINK   = 0     # FixedCoat.Base = #F794B8
    M_WHITE  = 1     # FixedCoat.Eye  = #FFFCF9
    M_FLOWER = 5     # #FFFFFF
    M_INK    = 6     # #372218
    M_BLUSH  = 7     # #FAC8D0
    M_MOUTH  = 15    # #F586A7
    M_YELLOW = 26    # #F7CE68

    mb = MeshBuilder(bones)

    # 1. Slim petite Sanrio figure body!
    add_slim_sanrio_body(mb, body_mat=M_WHITE, leg_arm_mat=M_WHITE)

    # 2. Cute compact fluffy white bunny puff tail tucked onto slim hip back
    mb.add_ellipsoid((0.0, 0.176, 0.196), (0.060, 0.058, 0.060), M_WHITE,
                     lambda p, u, v: {'tail1': 0.85, 'hips': 0.15}, nu=24, nv=16, shaded=True, shade_scale=1.1)

    # 3. Trim A-Line Pink Hood Capelet tailored to the slim shoulders & chest (Z = 0.305 .. 0.428)
    nz_c, nu_c = 14, 42
    zs_c = np.linspace(0.308, 0.428, nz_c)
    us_c = np.linspace(0.0, 2.0 * math.pi, nu_c, endpoint=False)
    Pc = np.zeros((nu_c, nz_c, 3), dtype=np.float64)
    Nc = np.zeros((nu_c, nz_c, 3), dtype=np.float64)
    for iv, z in enumerate(zs_c):
        t = iv / float(nz_c - 1)
        flare = 1.0 - 0.30 * (t ** 1.12)
        rx = 0.192 * flare
        ry = 0.174 * flare
        for iu, u in enumerate(us_c):
            cu, su = math.cos(u), math.sin(u)
            hem_wave = 0.006 * math.cos(6.0 * u) * (1.0 - t)
            Pc[iu, iv] = np.array([rx * cu, 0.004 + ry * su, z + hem_wave])
            n = np.array([cu / rx, su / ry, 0.28])
            if iv == 0:
                n = np.array([0.5 * cu, 0.5 * su, -0.7])
            Nc[iu, iv] = n / np.linalg.norm(n)
    mb.add_grid(Pc, Nc, M_PINK, lambda p, u, v: {'chest': 0.65 * (1.0 - v) + 0.25, 'neck': 0.65 * v + 0.10},
                shaded=True, wrap_u=True)

    # 4. Dainty White Ribbon Bow under Chin
    bow_w = lambda p, u, v: {'chest': 0.55, 'neck': 0.45}
    mb.add_ellipsoid((0.0, -0.170, 0.394), (0.020, 0.017, 0.019), M_FLOWER, bow_w, nu=18, nv=12, shaded=True)
    for side in (+1.0, -1.0):
        mb.add_ellipsoid((side * 0.044, -0.164, 0.397), (0.035, 0.017, 0.024), M_FLOWER, bow_w,
                         nu=20, nv=14, shaded=True, rot=rot_z(side * -12.0) @ rot_y(side * 10.0))
        tail_r = [
            (side * 0.014, -0.168, 0.384),
            (side * 0.028, -0.174, 0.360),
            (side * 0.038, -0.177, 0.338),
        ]
        mb.add_swept_tube(tail_r, [(0.013, 0.008), (0.016, 0.008), (0.010, 0.006)], M_FLOWER,
                          lambda p, u, s: {'chest': 0.70, 'neck': 0.30}, nu=14, cap_start=True, cap_end=True, shaded=True)

    # 5. Compact Sanrio Oval Head + Strawberry-Pink Rolled Bunny Hood
    HEAD_C = (0.0, -0.005, 0.626)
    HEAD_R_IN = (0.314, 0.270, 0.250)
    HEAD_R_OUT = (0.331, 0.286, 0.266)

    def head_w(p, u, v):
        wn = max(0.0, (0.425 - p[2]) / 0.07) * 0.35
        return {'head': 1.0 - wn, 'neck': wn}

    mb.add_ellipsoid(HEAD_C, HEAD_R_IN, M_WHITE, head_w, nu=48, nv=32, shaded=True, shade_scale=0.75)

    def mymelody_opening(theta):
        ct, st = math.cos(theta), math.sin(theta)
        x = 0.232 * ct
        if st >= 0.0:
            z = 0.576 + 0.142 * (st ** 0.86)
        else:
            z = 0.576 - 0.122 * ((-st) ** 0.88)
        return x, z

    add_rolled_hood(mb, HEAD_C, HEAD_R_IN, HEAD_R_OUT, mymelody_opening, M_PINK, head_w, n_theta=96, n_rings=34)

    # 6. Sleek, Rounded 2-Segment Pink Bunny-Hood Ears
    for side, eb1, eb2 in [(+1.0, 'ear.L', 'ear.L2'), (-1.0, 'ear.R', 'ear.R2')]:
        tip_dx = -0.014 if side < 0 else +0.010
        tip_dy = -0.018 if side < 0 else +0.005
        ear_pts = [
            (side * 0.118, +0.010, 0.795),
            (side * 0.128, +0.013, 0.870),
            (side * 0.136, +0.015, 0.952),
            (side * 0.140 + tip_dx * 0.4, +0.015 + tip_dy * 0.4, 1.034),
            (side * 0.138 + tip_dx * 0.8, +0.013 + tip_dy * 0.8, 1.112),
            (side * 0.132 + tip_dx,       +0.011 + tip_dy,       1.176),
        ]
        ear_rads = [
            (0.048, 0.074),
            (0.050, 0.080),
            (0.052, 0.085),
            (0.051, 0.086),
            (0.046, 0.076),
            (0.036, 0.052),
        ]
        def ear_w(p, u, s, b1=eb1, b2=eb2):
            if s < 0.22:
                wh = (0.22 - s) / 0.22 * 0.65
                return {'head': wh, b1: 1.0 - wh}
            elif s < 0.55:
                t = (s - 0.22) / 0.33
                return {b1: 1.0 - t * 0.5, b2: t * 0.5}
            else:
                t = min(1.0, (s - 0.55) / 0.30)
                return {b1: (1.0 - t) * 0.5, b2: 0.5 + t * 0.5}
        mb.add_swept_tube(ear_pts, ear_rads, M_PINK, ear_w, nu=28, cap_start=True, cap_end=True, shaded=True, up_hint=(0.0, 1.0, 0.0))

    # 7. White 4-Petal Flower with Buttercup-Yellow Center on Left Ear Base
    fl_cx, fl_cz = +0.180, 0.794
    fl_p, fl_n = head_surface_point(fl_cx, fl_cz, HEAD_C, HEAD_R_OUT, lift=0.019)
    fl_up = np.array([0.0, 0.0, 1.0])
    fl_t1 = np.cross(fl_up, fl_n); fl_t1 /= np.linalg.norm(fl_t1)
    fl_t2 = np.cross(fl_n, fl_t1); fl_t2 /= np.linalg.norm(fl_t2)
    fl_R = np.column_stack([fl_t1, fl_t2, fl_n])
    fl_w = lambda p, u, v: {'head': 0.72, 'ear.L': 0.28}

    for k in range(4):
        ang = math.radians(42.0 + k * 90.0)
        off = (math.cos(ang) * fl_t1 + math.sin(ang) * fl_t2) * 0.042
        pet_R = fl_R @ rot_z(42.0 + k * 90.0)
        mb.add_ellipsoid(fl_p + off, (0.038, 0.031, 0.017), M_FLOWER, fl_w, nu=20, nv=14, shaded=True, rot=pet_R)
    mb.add_ellipsoid(fl_p + fl_n * 0.011, (0.027, 0.027, 0.019), M_YELLOW, fl_w, nu=20, nv=14, shaded=True, rot=fl_R)

    # 8. Soft Blush + Buttercup-Yellow Oval Nose
    for side in (+1.0, -1.0):
        add_face_disc(mb, side * 0.178, 0.544, 0.030, 0.016, M_BLUSH, 'head', HEAD_C, HEAD_R_IN, lift=0.005, nu=20, nr=3, shaded=False)
    add_face_disc(mb, 0.0, 0.562, 0.021, 0.014, M_YELLOW, 'eyes_nose', HEAD_C, HEAD_R_IN, lift=0.0085, nu=22, nr=4, shaded=False)

    # 9. My Melody's 4 Sweet Sanrio Eye Expressions
    for side in (+1.0, -1.0):
        add_face_disc(mb, side * 0.124, 0.586, 0.023, 0.038, M_INK, 'eyes_def', HEAD_C, HEAD_R_IN, lift=0.0065, nu=26, nr=4, shaded=False)
        add_face_disc(mb, side * 0.118, 0.598, 0.0066, 0.0080, M_FLOWER, 'eyes_def', HEAD_C, HEAD_R_IN, lift=0.0092, nu=14, nr=2, shaded=False)

    for side in (+1.0, -1.0):
        arc = [
            (side * 0.098, 0.579),
            (side * 0.111, 0.595),
            (side * 0.125, 0.600),
            (side * 0.139, 0.594),
            (side * 0.151, 0.579),
        ]
        add_face_stroke(mb, arc, [0.0044, 0.0058, 0.0062, 0.0058, 0.0044], M_INK, 'eyes_blank', HEAD_C, HEAD_R_IN, lift=0.0085, nu=10, shaded=False)

    for side in (+1.0, -1.0):
        add_face_disc(mb, side * 0.124, 0.586, 0.025, 0.039, M_INK, 'eyes_teary', HEAD_C, HEAD_R_IN, lift=0.0065, nu=26, nr=4, shaded=False)
        add_face_disc(mb, side * 0.117, 0.598, 0.0088, 0.0105, M_FLOWER, 'eyes_teary', HEAD_C, HEAD_R_IN, lift=0.0095, nu=14, nr=2, shaded=False)
        add_face_disc(mb, side * 0.131, 0.560, 0.0078, 0.0060, M_FLOWER, 'eyes_teary', HEAD_C, HEAD_R_IN, lift=0.0095, nu=14, nr=2, shaded=False)

    for side in (+1.0, -1.0):
        arc = [
            (side * 0.098, 0.590),
            (side * 0.111, 0.578),
            (side * 0.125, 0.575),
            (side * 0.139, 0.579),
            (side * 0.151, 0.591),
        ]
        add_face_stroke(mb, arc, [0.0042, 0.0056, 0.0060, 0.0056, 0.0042], M_INK, 'eyes_shut', HEAD_C, HEAD_R_IN, lift=0.0085, nu=10, shaded=False)

    # 10. My Melody's 3 Sweet Mouth Expressions
    smile = [(-0.023, 0.522), (-0.011, 0.515), (0.0, 0.513), (+0.011, 0.515), (+0.023, 0.522)]
    add_face_stroke(mb, smile, [0.0038, 0.0046, 0.0048, 0.0046, 0.0038], M_INK, 'mouth_pout', HEAD_C, HEAD_R_IN, lift=0.0085, nu=9, shaded=False)

    add_face_disc(mb, 0.0, 0.517, 0.028, 0.019, M_INK, 'mouth_yaha', HEAD_C, HEAD_R_IN, lift=0.0062, nu=22, nr=4, shaded=False,
                  upper_cut=lambda lx, lz: 0.006)
    add_face_disc(mb, 0.0, 0.514, 0.022, 0.014, M_MOUTH, 'mouth_yaha', HEAD_C, HEAD_R_IN, lift=0.0076, nu=20, nr=3, shaded=False,
                  upper_cut=lambda lx, lz: 0.0035)

    w_smile = [(-0.026, 0.522), (-0.013, 0.514), (0.0, 0.520), (+0.013, 0.514), (+0.026, 0.522)]
    add_face_stroke(mb, w_smile, [0.0038, 0.0044, 0.0042, 0.0044, 0.0038], M_INK, 'mouth_blep', HEAD_C, HEAD_R_IN, lift=0.0085, nu=9, shaded=False)

    # 11. Build 35 Animation Clips & retarget limb/ear/tail pivots cleanly!
    out_clips = []
    for cl in src_clips:
        cnt = cl['count']
        new_d = np.zeros((cnt, len(bones), 10), dtype=np.float32)
        new_d[:, :len(src_bones), :] = cl['data']
        new_d[:, -1, :7] = cl['data'][:, eyes_def_i, :7]
        new_d[:, -1, 7:10] = 1.0
        out_clips.append({
            'name': cl['name'], 'count': cnt, 'loop': cl['loop'],
            'seconds': cl['seconds'], 'frames': cl['frames'], 'fps': cl['fps'], 'data': new_d
        })

    idle_ref = out_clips[0]['data'][0].copy()
    mom_map = {b: i for i, b in enumerate(mom_bones)}
    src_map = {b: i for i, b in enumerate(bones)}
    both_cl = next(c for c in out_clips if c['name'] == 'both')['data']
    mid_both = len(both_cl) // 2

    for mc in mom_clips:
        if mc['name'] in ('please', 'cry'):
            cnt = mc['count']
            nd = np.tile(idle_ref[None, :, :], (cnt, 1, 1))
            for bname in ['hips', 'leg.L', 'leg.R', 'spine', 'chest', 'neck', 'head']:
                nd[:, src_map[bname], :] = mc['data'][:, mom_map[bname], :]
            for f in range(cnt):
                env = math.sin(min(1.0, min(f, cnt - 1 - f) / max(1.0, cnt * 0.18)) * 0.5 * math.pi)
                wob = 0.018 * math.sin(f * 0.45) * env
                for ab in ['arm.L', 'arm.R']:
                    ai = src_map[ab]
                    nd[f, ai, :7] = (1.0 - env) * idle_ref[ai, :7] + env * both_cl[mid_both, ai, :7]
                    nd[f, ai, 2] += 0.042 * env + wob
                    q = nd[f, ai, 3:7]
                    qn = np.linalg.norm(q)
                    if qn > 1e-6:
                        nd[f, ai, 3:7] = q / qn
                    nd[f, ai, 7:10] = 1.0
                dh = nd[f, src_map['head'], :3] - idle_ref[src_map['head'], :3]
                for eb in ['ear.L', 'ear.L2', 'ear.R', 'ear.R2']:
                    nd[f, src_map[eb], :3] = idle_ref[src_map[eb], :3] + dh
            nd[:, src_map['eyes_nose'], :7] = mc['data'][:, mom_map['eyes_def'], :7]
            nd[:, src_map['eyes_nose'], 7:10] = 1.0
            nd[:, src_map['eyes_def'], 7:10] = 0.0
            nd[:, src_map['mouth_pout'], 7:10] = 0.0
            if mc['name'] == 'please':
                nd[:, src_map['eyes_blank'], :7] = mc['data'][:, mom_map['eyes_def'], :7]
                nd[:, src_map['eyes_blank'], 7:10] = 1.0
                nd[:, src_map['mouth_yaha'], :7] = mc['data'][:, mom_map['mouth_def'], :7]
                nd[:, src_map['mouth_yaha'], 7:10] = 1.0
            else:
                nd[:, src_map['eyes_teary'], :7] = mc['data'][:, mom_map['eyes_def'], :7]
                nd[:, src_map['eyes_teary'], 7:10] = 1.0
                nd[:, src_map['mouth_blep'], :7] = mc['data'][:, mom_map['mouth_def'], :7]
                nd[:, src_map['mouth_blep'], 7:10] = 1.0
            out_clips.append({
                'name': mc['name'], 'count': cnt, 'loop': mc['loop'],
                'seconds': mc['seconds'], 'frames': mc['frames'], 'fps': mc['fps'], 'data': nd
            })

    retarget_bone_pivot(bones, invs, out_clips, 'arm.L', (+0.142, -0.012, 0.372), motion_scale=0.70)
    retarget_bone_pivot(bones, invs, out_clips, 'arm.R', (-0.142, -0.012, 0.372), motion_scale=0.70)
    retarget_bone_pivot(bones, invs, out_clips, 'tail1', (0.000, +0.165, 0.195), motion_scale=0.80)
    retarget_bone_pivot(bones, invs, out_clips, 'ear.L', (+0.118, +0.012, 0.805), motion_scale=0.90)
    retarget_bone_pivot(bones, invs, out_clips, 'ear.L2', (+0.138, +0.015, 0.990), motion_scale=0.90)
    retarget_bone_pivot(bones, invs, out_clips, 'ear.R', (-0.118, +0.012, 0.805), motion_scale=0.90)
    retarget_bone_pivot(bones, invs, out_clips, 'ear.R2', (-0.138, +0.015, 0.990), motion_scale=0.90)

    shift_upper_body_down(mb, bones, invs, out_clips, dz=-0.074)
    add_short_sanrio_legs(mb, leg_mat=M_WHITE)
    retarget_bone_pivot(bones, invs, out_clips, 'leg.L', (+0.064, 0.000, 0.078), motion_scale=0.46)
    retarget_bone_pivot(bones, invs, out_clips, 'leg.R', (-0.064, 0.000, 0.078), motion_scale=0.46)

    write_cat3_bin(os.path.join(SCRATCH, 'mymelody3d.bin'), bones, invs, mb, out_clips)


if __name__ == '__main__':
    build_kuromi()
    build_mymelody()
