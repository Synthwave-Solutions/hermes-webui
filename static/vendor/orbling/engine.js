/*! Orbling © Timotej Kochjar | MIT + Commons Clause | see LICENSE.txt */
var q_=Object.defineProperty;var T=(_,e,n)=>()=>{if(n)throw n[0];try{return _&&(e=_(_=0)),e}catch(t){throw n=[t],t}};var H=(_,e)=>{for(var n in e)q_(_,n,{get:e[n],enumerable:!0})};var Gn={};H(Gn,{default:()=>ut});var ut,Nn=T(()=>{ut={fragment:`#version 300 es
precision highp float;
precision highp int;
struct Orb {
vec4 head;
vec4 body;
vec4 fx;
vec4 eye;
vec4 look;
vec4 tint;
vec3 wob;
float reach;
vec3 motion;
float roll;
vec2 gear;
vec2 brow;
vec2 form;
vec2 size;
vec4 pupils;
vec3 cloth;
float time;
float seed;
float slack;
vec2 origin;
};
struct Hit {
vec3 p;
vec3 q;
vec3 b;
vec3 n;
vec3 nq;
vec3 dir;
float ao;
};
struct Ray {
vec3 origin;
vec3 dir;
};
struct Trace {
float at;
float cover;
};
const vec4 SHADOW = vec4(0.05, 0.1, 0.3, 1.0);
const bool MOONLIT = true;
const vec3 LIGHT = vec3(-0.42333376, 0.7196674, 0.55033386);
const vec3 NAVY = vec3(0.03, 0.075, 0.25);
layout(std140) uniform OrbBlock { Orb _group_0_binding_0; };
mat3x3 toHead = mat3x3(0.0);
mat3x3 spinHead = mat3x3(0.0);
float scale = 0.0;
float pixel = 0.0;
float sink = 0.0;
vec2 coord = vec2(0.0);
layout(location = 0) out vec4 _fs2p_location0;
float grow(vec3 b) {
float gear = _group_0_binding_0.gear.x;
float _e18 = _group_0_binding_0.time;
return smoothstep(0.0, 1.0, (((gear * 2.1) - (0.55 + (0.5 * b.y))) + ((0.1 * sin(((b.x * 4.0) + (_e18 * 7.0)))) * (1.0 - gear))));
}
float shape(vec3 q, vec3 b_1) {
vec3 n_2 = normalize(b_1);
float _e8 = _group_0_binding_0.time;
float _e20 = _group_0_binding_0.time;
float _e29 = _group_0_binding_0.wob.z;
float ripple = (((0.016 * sin(((n_2.x * 2.4) + (_e8 * 1.2)))) * sin(((n_2.y * 2.6) + (_e20 * 0.9)))) * (1.0 + (_e29 * 1.8)));
float _e42 = _group_0_binding_0.motion.x;
float _e50 = _group_0_binding_0.time;
return (((length(b_1) - 1.0) - ripple) - ((0.02 * _e42) * sin((((n_2.y * 8.0) - (_e50 * 8.0)) + (n_2.x * 2.0)))));
}
vec3 sky(vec3 r, float shift) {
float _e8 = _group_0_binding_0.time;
float y = (((r.y + (0.1 * sin(((r.x * 2.6) + (_e8 * 0.35))))) + 0.16) + shift);
vec3 low = mix(vec3(0.76, 0.89, 1.0), vec3(0.55, 0.76, 1.0), smoothstep(-1.0, -0.2, y));
vec3 high = mix(vec3(0.93, 0.975, 1.0), vec3(0.5, 0.72, 1.0), smoothstep(0.1, 1.35, y));
float line = ((y + 0.12) * 6.5);
return mix(mix(low, high, smoothstep(-0.1, 0.06, y)), vec3(0.38, 0.62, 0.97), (exp((-(line) * line)) * 0.85));
}
float noise(vec3 x) {
vec3 f = vec3(0.0);
vec3 i_2 = floor(x);
f = fract(x);
vec3 _e4 = f;
vec3 _e5 = f;
vec3 _e7 = f;
f = ((_e4 * _e5) * (vec3(3.0) - (2.0 * _e7)));
vec3 a_6 = (fract(((i_2 * 0.3183099) + vec3(0.1))) * 17.0);
vec3 b_7 = (fract((((i_2 + vec3(1.0)) * 0.3183099) + vec3(0.1))) * 17.0);
vec4 X = vec4(a_6.x, b_7.x, a_6.x, b_7.x);
vec4 Y = vec4(a_6.y, a_6.y, b_7.y, b_7.y);
vec4 P = (X * Y);
vec4 S = (X + Y);
vec4 g_1 = fract(((P * a_6.z) * (S + vec4(a_6.z))));
vec4 h_3 = fract(((P * b_7.z) * (S + vec4(b_7.z))));
float _e66 = f.x;
vec4 m = mix(vec4(g_1.xz, h_3.xz), vec4(g_1.yw, h_3.yw), _e66);
float _e71 = f.y;
vec2 k_2 = mix(m.xz, m.yw, _e71);
float _e76 = f.z;
return mix(k_2.x, k_2.y, _e76);
}
vec3 noise3_(vec3 x_1, vec2 gap) {
float _e2 = noise(x_1);
float _e6 = noise((x_1 + vec3(gap.x)));
float _e10 = noise((x_1 + vec3(gap.y)));
return vec3(_e2, _e6, _e10);
}
mat2x2 rot(float a) {
float c_4 = cos(a);
float s = sin(a);
return mat2x2(vec2(c_4, -(s)), vec2(s, c_4));
}
float eye(vec3 n, float side, vec2 look, float brow) {
vec2 e = vec2(0.0);
float w = 0.0;
float h = 0.0;
float _e7 = _group_0_binding_0.eye.z;
float a_7 = (side * _e7);
vec3 f_1 = normalize(vec3(sin(a_7), 0.05, cos(a_7)));
if ((dot(n, f_1) < 0.15)) {
return 9.0;
}
vec3 r_2 = normalize(cross(vec3(0.0, 1.0, 0.0), f_1));
mat2x2 _e24 = rot(brow);
e = (_e24 * vec2(dot(n, r_2), dot(n, cross(f_1, r_2))));
float _e34 = _group_0_binding_0.eye.x;
float _e40 = _group_0_binding_0.fx.x;
w = ((_e34 * look.x) * mix(1.14, 1.0, clamp(_e40, 0.0, 1.0)));
float _e50 = _group_0_binding_0.eye.y;
float _e56 = _group_0_binding_0.fx.x;
h = max(((_e50 * look.y) * _e56), 0.02);
float _e61 = h;
float _e62 = w;
if ((_e61 < _e62)) {
vec2 _e64 = e;
e = _e64.yx;
float t_1 = w;
float _e67 = h;
w = _e67;
h = t_1;
}
float _e70 = e.y;
float _e71 = w;
float _e72 = h;
float _e74 = h;
float _e75 = w;
float _e78 = e.y;
e.y = (_e78 - clamp(_e70, (_e71 - _e72), (_e74 - _e75)));
vec2 _e80 = e;
float _e82 = w;
return (length(_e80) - _e82);
}
float eyes(vec3 n_1) {
float _e4 = _group_0_binding_0.eye.x;
if ((_e4 < 0.004)) {
return 9.0;
}
vec4 _e11 = _group_0_binding_0.look;
float _e16 = _group_0_binding_0.brow.x;
float _e17 = eye(n_1, -1.0, _e11.xy, _e16);
vec4 _e21 = _group_0_binding_0.look;
float _e26 = _group_0_binding_0.brow.y;
float _e27 = eye(n_1, 1.0, _e21.zw, _e26);
return min(_e17, _e27);
}
float inked(float e_1) {
return (1.0 - smoothstep(-0.006, 0.01, e_1));
}
vec4 shade(Hit h_1) {
vec3 col = vec3(0.0);
float time = _group_0_binding_0.time;
vec3 _e19 = noise3_((((h_1.q * 1.7) + vec3(0.0, (time * 0.16), 0.0)) + vec3(3.0)), vec2(14.0, 28.0));
vec3 slow = (_e19 - vec3(0.5));
float _e30 = noise(((h_1.q * 3.6) + vec3((time * 0.2))));
float _e37 = noise(((h_1.q * 3.6) + vec3(9.0)));
float _e48 = noise((((h_1.q * 3.6) + vec3(21.0)) - vec3((time * 0.2))));
vec3 quick = (vec3(_e30, _e37, _e48) - vec3(0.5));
float _e55 = eyes(normalize(h_1.q));
mat3x3 _e57 = toHead;
vec3 bumps = (((transpose(_e57) * (slow + (0.35 * quick))) * 0.34) * mix(0.3, 1.0, smoothstep(0.0, 0.3, _e55)));
vec3 n_3 = normalize((h_1.n + bumps));
vec3 r_3 = reflect(h_1.dir, n_3);
vec3 _e78 = sky(r_3, -0.012);
vec3 _e81 = sky(r_3, 0.0);
vec3 _e84 = sky(r_3, 0.016);
col = vec3(_e78.x, _e81.y, _e84.z);
vec3 _e103 = col;
col = (_e103 * mix(vec3(0.8, 0.88, 1.0), vec3(1.05), clamp(((dot(h_1.n, LIGHT) * 0.5) + 0.62), 0.0, 1.0)));
vec3 _e105 = col;
col = mix(_e105, vec3(0.7, 0.85, 1.0), (pow((1.0 - clamp(dot(-(h_1.dir), h_1.n), 0.0, 1.0)), 3.0) * 0.55));
vec3 calm = reflect(h_1.dir, normalize(mix(h_1.n, n_3, 0.18)));
float lamp = (smoothstep(0.52, 0.24, length(((calm.xz - vec2(-0.34, 0.3)) * vec2(0.85, 1.15)))) * step(0.0, calm.y));
vec3 _e145 = col;
col = mix(_e145, vec3(0.975, 0.99, 1.0), (lamp * 0.85));
vec3 ink = (vec3(0.033, 0.0825, 0.275) + vec3((0.6 * pow(clamp(dot(reflect(h_1.dir, h_1.n), LIGHT), 0.0, 1.0), 180.0))));
vec3 _e169 = col;
float _e170 = inked(_e55);
return vec4(min(mix(_e169, ink, _e170), vec3(1.0)), 1.0);
}
float hash(vec3 v) {
vec3 p_5 = (fract(((v * 0.3183099) + vec3(0.1))) * 17.0);
return fract((((p_5.x * p_5.y) * p_5.z) * ((p_5.x + p_5.y) + p_5.z)));
}
float fbm(vec3 p) {
float _e1 = noise(p);
float _e9 = noise(((p * 2.03) + vec3(7.0)));
float _e18 = noise(((p * 4.1) + vec3(3.0)));
return (((_e1 * 0.55) + (_e9 * 0.28)) + (_e18 * 0.17));
}
float smin(float a_1, float b_2, float k) {
float h_4 = (max((k - abs((a_1 - b_2))), 0.0) / k);
return (min(a_1, b_2) - (((h_4 * h_4) * k) * 0.25));
}
float cogs(vec3 b_3) {
float a_2 = 0.0;
float l_2 = length(b_3.xy);
float _e9 = _group_0_binding_0.gear.y;
a_2 = ((atan(b_3.y, b_3.x) + _e9) + 0.5236);
float _e14 = a_2;
float _e15 = a_2;
a_2 = ((_e14 - (1.0472 * floor((_e15 / 1.0472)))) - 0.5236);
float _e24 = a_2;
float _e26 = a_2;
vec2 v_1 = (l_2 * vec2(cos(_e24), abs(sin(_e26))));
vec2 k_3 = vec2((abs((v_1.x - 0.8)) - 0.18), ((v_1.y - 0.215) + (0.16 * (v_1.x - 0.8))));
float t_2 = ((length(max(k_3, vec2(0.0))) + min(max(k_3.x, k_3.y), 0.0)) - 0.045);
float _e62 = smin((l_2 - 0.76), t_2, 0.07);
float z = (length(vec3(b_3.xy, (abs(b_3.z) + 0.38))) - 1.24);
float h_5 = (max((0.16 - abs((_e62 - z))), 0.0) / 0.16);
return (max(_e62, z) + ((h_5 * h_5) * 0.04));
}
vec3 toBody(vec3 at) {
vec3 p_1 = vec3(0.0);
p_1 = at;
float _e6 = _group_0_binding_0.body.z;
float _e9 = p_1.y;
p_1.y = (_e9 + (1.0 - _e6));
float _e14 = _group_0_binding_0.body.w;
mat2x2 _e16 = rot(-(_e14));
vec3 _e17 = p_1;
vec2 leaned = (_e16 * _e17.xy);
float _e24 = _group_0_binding_0.wob.x;
float _e34 = p_1.z;
p_1 = vec3((leaned.x - (((_e24 * leaned.y) * leaned.y) * 0.16)), leaned.y, _e34);
vec3 _e36 = p_1;
vec4 _e39 = _group_0_binding_0.body;
p_1 = (_e36 / _e39.xyx);
float _e44 = sink;
float _e47 = p_1.y;
p_1.y = (_e47 - (1.0 - _e44));
vec3 _e49 = p_1;
return _e49;
}
float smax(float a_3, float b_4, float k_1) {
float _e5 = smin(-(a_3), -(b_4), k_1);
return -(_e5);
}
vec3 ramp(vec3 a_4, vec3 b_5, vec3 c, vec3 d, float at_1) {
float t_3 = (clamp(at_1, 0.0, 1.0) * 3.0);
if ((t_3 < 1.0)) {
return mix(a_4, b_5, t_3);
}
if ((t_3 < 2.0)) {
return mix(b_5, c, (t_3 - 1.0));
}
return mix(c, d, (t_3 - 2.0));
}
float window(vec3 r_1) {
float pane = ((smoothstep(0.56, 0.7, r_1.y) * smoothstep(0.97, 0.88, r_1.y)) * smoothstep(0.52, 0.36, abs((r_1.x + 0.34))));
float lamp_1 = smoothstep(0.95, 0.98, dot(r_1, vec3(0.7644708, 0.20385888, 0.6115766)));
return (((pane * 0.85) + (0.4 * lamp_1)) + (0.14 * smoothstep(-0.2, 1.0, r_1.y)));
}
float cubed() {
float _e3 = _group_0_binding_0.form.x;
float _e8 = _group_0_binding_0.gear.x;
return (clamp(_e3, 0.0, 1.0) * (1.0 - _e8));
}
float peak(vec3 q_1) {
vec4 d_1 = vec4(0.0);
d_1 = max(vec4(((0.8 * abs(q_1.x)) + (0.45 * q_1.y)), ((0.8 * abs(q_1.z)) + (0.45 * q_1.y)), (-0.8 * q_1.y), (0.52 * q_1.y)), vec4(0.0001));
vec4 _e28 = d_1;
vec4 _e29 = d_1;
d_1 = (_e29 * _e28);
vec4 _e31 = d_1;
vec4 _e32 = d_1;
d_1 = (_e32 * _e31);
vec4 _e34 = d_1;
vec4 _e35 = d_1;
d_1 = (_e35 * _e34);
float _e38 = d_1.x;
float _e40 = d_1.y;
float _e43 = d_1.z;
float _e46 = d_1.w;
return (pow((((_e38 + _e40) + _e43) + _e46), 0.125) / ((0.565 * length(q_1)) + 0.0001));
}
float boxy(vec3 q_2) {
vec3 a_5 = vec3(0.0);
float form_1 = _group_0_binding_0.form.x;
if ((abs(form_1) < 0.001)) {
return 1.0;
}
if ((form_1 < 0.0)) {
float _e11 = peak(q_2);
float _e16 = _group_0_binding_0.gear.x;
return mix(1.0, _e11, (-(form_1) * (1.0 - _e16)));
}
a_5 = (abs(q_2) + vec3(0.0001));
float _e28 = a_5.x;
float _e30 = a_5.y;
float _e32 = a_5.z;
float m_1 = max(_e28, max(_e30, _e32));
vec3 _e35 = a_5;
a_5 = (_e35 / vec3(m_1));
vec3 _e38 = a_5;
vec3 _e39 = a_5;
vec3 _e41 = a_5;
a_5 = (_e41 * (_e38 * _e39));
vec3 _e43 = a_5;
vec3 _e44 = a_5;
a_5 = (_e44 * _e43);
float _e47 = a_5.x;
float _e49 = a_5.y;
float _e52 = a_5.z;
float l_3 = (m_1 * pow(((_e47 + _e49) + _e52), 0.16667));
float _e66 = _group_0_binding_0.gear.x;
return mix(1.0, (l_3 / ((0.865 * length(q_2)) + 0.0001)), (form_1 * (1.0 - _e66)));
}
void setup() {
float gear_1 = _group_0_binding_0.gear.x;
float _e8 = _group_0_binding_0.form.x;
float _e17 = _group_0_binding_0.form.x;
sink = ((((_e8 > 0.0) ? 0.135 : -0.3) * _e17) * (1.0 - gear_1));
vec4 _e24 = _group_0_binding_0.head;
vec4 c_5 = cos(_e24);
vec4 _e28 = _group_0_binding_0.head;
vec4 s_1 = sin(_e28);
mat3x3 yaw = mat3x3(vec3(c_5.x, 0.0, s_1.x), vec3(0.0, 1.0, 0.0), vec3(-(s_1.x), 0.0, c_5.x));
mat3x3 pitch = mat3x3(vec3(1.0, 0.0, 0.0), vec3(0.0, c_5.y, -(s_1.y)), vec3(0.0, s_1.y, c_5.y));
mat3x3 roll = mat3x3(vec3(c_5.z, -(s_1.z), 0.0), vec3(s_1.z, c_5.z, 0.0), vec3(0.0, 0.0, 1.0));
toHead = ((roll * transpose(pitch)) * yaw);
float _e79 = _group_0_binding_0.head.w;
if ((_e79 != 0.0)) {
vec3 k_4 = vec3(-0.19081, 0.98163, 0.0);
float t_4 = (1.0 - c_5.w);
mat3x3 _e129 = toHead;
toHead = (_e129 * mat3x3(vec3((((t_4 * k_4.x) * k_4.x) + c_5.w), ((t_4 * k_4.x) * k_4.y), (s_1.w * k_4.y)), vec3(((t_4 * k_4.x) * k_4.y), (((t_4 * k_4.y) * k_4.y) + c_5.w), (-(s_1.w) * k_4.x)), vec3((-(s_1.w) * k_4.y), (s_1.w * k_4.x), c_5.w)));
}
float _e133 = _group_0_binding_0.roll;
float rc = cos(_e133);
float _e137 = _group_0_binding_0.roll;
float rs = sin(_e137);
spinHead = mat3x3(vec3(rc, rs, 0.0), vec3(-(rs), rc, 0.0), vec3(0.0, 0.0, 1.0));
mat3x3 _e152 = spinHead;
mat3x3 _e153 = toHead;
toHead = (_e153 * _e152);
float _e159 = _group_0_binding_0.body.x;
float _e163 = _group_0_binding_0.body.y;
float _e175 = _group_0_binding_0.form.x;
float _e184 = _group_0_binding_0.form.x;
scale = (((min(_e159, _e163) * 0.72) * (1.0 - (0.22 * gear_1))) * ((1.0 - (0.3 * clamp(_e175, 0.0, 1.0))) - (0.45 * clamp(-(_e184), 0.0, 1.0))));
return;
}
Ray camera() {
vec2 _e1 = coord;
vec2 _e6 = _group_0_binding_0.size;
float _e11 = _group_0_binding_0.size.y;
vec2 uv = (((_e1 * 2.0) - _e6) / vec2(_e11));
float _e18 = _group_0_binding_0.form.y;
float _e22 = _group_0_binding_0.size.y;
pixel = (16.83 / (_e18 * _e22));
vec3 origin = vec3(0.0, 0.5, 8.5);
vec3 f_2 = normalize((vec3(0.0, -0.02, 0.0) - origin));
vec3 r_4 = normalize(cross(f_2, vec3(0.0, 1.0, 0.0)));
float _e45 = _group_0_binding_0.form.y;
return Ray(origin, normalize((((f_2 * _e45) + (uv.x * r_4)) + (uv.y * cross(r_4, f_2)))));
}
float leave(Ray ray) {
float h_6 = _group_0_binding_0.body.y;
float _e8 = _group_0_binding_0.wob.x;
float b_8 = (((0.16 * _e8) * h_6) * h_6);
float _e16 = _group_0_binding_0.body.w;
mat2x2 _e17 = rot(_e16);
float _e19 = sink;
vec2 c_6 = (_e17 * vec2(b_8, (h_6 * (1.0 - _e19))));
float _e32 = _group_0_binding_0.body.z;
vec3 k_5 = (vec3(c_6.x, ((c_6.y - 1.0) + _e32), 0.0) - ray.origin);
float _e40 = _group_0_binding_0.reach;
float _e44 = _group_0_binding_0.body.x;
float _e52 = pixel;
float r_5 = (((_e40 * max(_e44, h_6)) + (4.0 * abs(b_8))) + (_e52 * 4.0));
float m_2 = dot(k_5, ray.dir);
float d_2 = (((r_5 * r_5) - dot(k_5, k_5)) + (m_2 * m_2));
return ((d_2 < 0.0) ? -1.0 : (m_2 + sqrt(max(d_2, 0.0))));
}
float ground(Ray ray_1) {
float t_5 = ((-1.02 - ray_1.origin.y) / ray_1.dir.y);
if ((t_5 < 0.0)) {
return 0.0;
}
vec3 g_2 = (ray_1.origin + (ray_1.dir * t_5));
float _e18 = _group_0_binding_0.body.z;
float h_7 = max(_e18, 0.0);
float _e25 = _group_0_binding_0.body.x;
vec2 e_2 = (g_2.xz / vec2((_e25 * (0.95 + (h_7 * 0.3))), (0.8 + (h_7 * 0.3))));
return ((exp((-(dot(e_2, e_2)) * 2.4)) * 0.3) / (1.0 + (h_7 * 2.2)));
}
float form(vec3 q_3, vec3 b_6) {
float _e2 = boxy(q_3);
float _e5 = shape((q_3 * _e2), (b_6 * _e2));
float _e9 = _group_0_binding_0.gear.x;
if ((_e9 <= 0.001)) {
return _e5;
}
float _e12 = cogs(b_6);
float _e23 = grow(b_6);
return mix(_e5, (_e12 + (clamp(((_e5 - length(b_6)) + 1.0), -0.13, 0.26) * 0.0)), _e23);
}
float map(vec3 p_2) {
vec3 _e1 = toBody(p_2);
mat3x3 _e3 = toHead;
float _e5 = form((_e3 * _e1), _e1);
float _e7 = scale;
return (_e5 * _e7);
}
vec3 normal(vec3 p_3) {
vec2 e_3 = vec2(0.004, -0.004);
float _e7 = map((p_3 + e_3.xyy));
float _e12 = map((p_3 + e_3.yyx));
float _e18 = map((p_3 + e_3.yxy));
float _e24 = map((p_3 + e_3.xxx));
return normalize(((((e_3.xyy * _e7) + (e_3.yyx * _e12)) + (e_3.yxy * _e18)) + (e_3.xxx * _e24)));
}
Hit surface(vec3 p_4, vec3 dir) {
vec3 _e2 = normal(p_4);
vec3 _e3 = toBody(p_4);
mat3x3 _e5 = toHead;
vec3 q_4 = (_e5 * _e3);
float _e7 = boxy(q_4);
float _e11 = map((p_4 + (_e2 * 0.16)));
float _e13 = scale;
float _e22 = map((p_4 + (_e2 * 0.4)));
float _e24 = scale;
float ao = clamp((((_e11 / (0.16 * _e13)) * 0.6) + ((_e22 / (0.4 * _e24)) * 0.4)), 0.0, 1.0);
mat3x3 _e35 = toHead;
return Hit(p_4, (q_4 * _e7), (_e3 * _e7), _e2, (_e35 * _e2), dir, ao);
}
Trace trace(Ray ray_2) {
float t = 6.6;
float nearest = 1000.0;
float at_2 = 0.0;
int i = 0;
float _e1 = leave(ray_2);
float end = min(_e1, 10.8);
float _e8 = t;
at_2 = _e8;
bool loop_init = true;
while(true) {
if (!loop_init) {
int _e35 = i;
i = (_e35 + 1);
}
loop_init = false;
int _e12 = i;
float _e15 = t;
if (((_e12 < 72) && (_e15 <= end))) {
} else {
break;
}
{
float _e20 = t;
float _e23 = map((ray_2.origin + (ray_2.dir * _e20)));
float _e24 = nearest;
if ((_e23 < _e24)) {
nearest = _e23;
float _e26 = t;
at_2 = _e26;
}
if ((_e23 < 0.0016)) {
float _e29 = t;
return Trace(_e29, 1.0);
}
float _e32 = t;
t = (_e32 + _e23);
}
}
float _e37 = at_2;
float _e39 = pixel;
float _e42 = nearest;
return Trace(_e37, (1.0 - smoothstep(0.0, (_e39 * 1.3), _e42)));
}
vec4 moonlit(vec4 c_1, Hit h_2) {
float lum = dot(c_1.xyz, vec3(0.3, 0.59, 0.11));
float rim = ((pow((1.0 - clamp(dot(h_2.n, -(h_2.dir)), 0.0, 1.0)), 2.4) * smoothstep(0.8, 0.25, lum)) * smoothstep(0.0, 0.15, (c_1.z - c_1.x)));
return vec4(mix(c_1.xyz, vec3(0.6, 0.79, 1.0), ((rim * 0.85) * c_1.w)), c_1.w);
}
vec4 paint() {
vec4 c_2 = vec4(0.0);
Ray _e0 = camera();
float _e1 = ground(_e0);
float shadow = (_e1 * 1.0);
vec4 floor_ = vec4((vec3(0.05, 0.1, 0.3) * shadow), shadow);
Trace _e10 = trace(_e0);
if ((_e10.cover <= 0.0)) {
return floor_;
}
Hit _e20 = surface((_e0.origin + (_e0.dir * _e10.at)), _e0.dir);
vec4 _e21 = shade(_e20);
c_2 = _e21;
float _e27 = _group_0_binding_0.fx.z;
if ((MOONLIT && (_e27 > 0.5))) {
vec4 _e31 = c_2;
vec4 _e32 = moonlit(_e31, _e20);
c_2 = _e32;
}
float _e34 = c_2.w;
float a_8 = (_e34 * _e10.cover);
vec4 _e37 = c_2;
return (vec4((_e37.xyz * a_8), a_8) + (floor_ * (1.0 - a_8)));
}
vec3 gamut(float l, vec2 ab) {
vec3 g = vec3(0.0);
g = vec3(((l + (0.3963 * ab.x)) + (0.2158 * ab.y)), ((l - (0.1056 * ab.x)) - (0.0639 * ab.y)), ((l - (0.0895 * ab.x)) - (1.2915 * ab.y)));
vec3 _e28 = g;
vec3 _e29 = g;
vec3 _e31 = g;
g = ((_e28 * _e29) * _e31);
vec3 _e33 = g;
vec3 _e39 = g;
vec3 _e45 = g;
return vec3(dot(_e33, vec3(4.0767, -3.3077, 0.231)), dot(_e39, vec3(-1.2684, 2.6098, -0.3413)), dot(_e45, vec3(-0.0042, -0.7034, 1.7076)));
}
bool fits(vec3 u) {
return ((min(u.x, min(u.y, u.z)) > -0.004) && (max(u.x, max(u.y, u.z)) < 1.004));
}
vec3 tinted(vec3 c_3) {
float l_1 = 0.0;
vec3 u_1 = vec3(0.0);
float lo = 0.0;
float hi = 1.0;
int i_1 = 0;
vec3 k_6 = pow(clamp(c_3, vec3(0.0), vec3(1.0)), vec3(2.2));
vec3 m_3 = pow(vec3(dot(k_6, vec3(0.4122, 0.5363, 0.0515)), dot(k_6, vec3(0.2119, 0.6807, 0.1074)), dot(k_6, vec3(0.0883, 0.2817, 0.63))), vec3(0.33333334));
l_1 = dot(m_3, vec3(0.2105, 0.7936, -0.0041));
vec2 ab_1 = vec2(dot(m_3, vec3(1.978, -2.4286, 0.4506)), dot(m_3, vec3(0.0259, 0.7828, -0.8087)));
float w_1 = smoothstep(0.015, -0.03, ab_1.y);
float _e48 = _group_0_binding_0.tint.x;
float _e52 = _group_0_binding_0.tint.w;
float _e53 = l_1;
mat2x2 _e60 = rot((_e48 - (_e52 * max(0.0, (0.62 - _e53)))));
float _e66 = _group_0_binding_0.tint.y;
vec2 turned = ((transpose(_e60) * ab_1) * _e66);
float _e68 = l_1;
float _e69 = l_1;
float _e75 = _group_0_binding_0.tint.z;
float _e77 = l_1;
l_1 = mix(_e68, pow(max(_e69, 0.001), _e75), smoothstep(0.15, 0.5, _e77));
float _e82 = l_1;
vec3 _e83 = gamut(_e82, turned);
u_1 = _e83;
vec3 _e85 = u_1;
bool _e86 = fits(_e85);
if (!(_e86)) {
bool loop_init_1 = true;
while(true) {
if (!loop_init_1) {
int _e107 = i_1;
i_1 = (_e107 + 1);
}
loop_init_1 = false;
int _e94 = i_1;
if ((_e94 < 9)) {
} else {
break;
}
{
float _e97 = lo;
float _e98 = hi;
float mid = ((_e97 + _e98) * 0.5);
float _e102 = l_1;
vec3 _e104 = gamut(_e102, (turned * mid));
bool _e105 = fits(_e104);
if (_e105) {
lo = mid;
} else {
hi = mid;
}
}
}
float _e109 = l_1;
float _e110 = lo;
vec3 _e112 = gamut(_e109, (turned * _e110));
u_1 = _e112;
}
vec3 _e113 = u_1;
return mix(c_3, pow(clamp(_e113, vec3(0.0), vec3(1.0)), vec3(0.45454547)), w_1);
}
vec4 painted(vec4 position_1) {
vec2 _e4 = _group_0_binding_0.origin;
vec2 at_3 = (position_1.xy - _e4);
float _e11 = _group_0_binding_0.size.y;
coord = vec2(at_3.x, (_e11 - at_3.y));
setup();
vec4 _e15 = paint();
float _e19 = _group_0_binding_0.tint.x;
float _e25 = _group_0_binding_0.tint.y;
if ((((_e19 == 0.0) && (_e25 == 1.0)) || (_e15.w <= 0.002))) {
return _e15;
}
vec3 _e37 = tinted((_e15.xyz / vec3(_e15.w)));
return vec4((_e37 * _e15.w), _e15.w);
}
void main() {
vec4 position = gl_FragCoord;
vec4 _e1 = painted(position);
_fs2p_location0 = _e1;
return;
}`}});var Cn={};H(Cn,{default:()=>dt});var dt,Un=T(()=>{dt={fragment:`#version 300 es
precision highp float;
precision highp int;
struct Orb {
vec4 head;
vec4 body;
vec4 fx;
vec4 eye;
vec4 look;
vec4 tint;
vec3 wob;
float reach;
vec3 motion;
float roll;
vec2 gear;
vec2 brow;
vec2 form;
vec2 size;
vec4 pupils;
vec3 cloth;
float time;
float seed;
float slack;
vec2 origin;
};
struct Hit {
vec3 p;
vec3 q;
vec3 b;
vec3 n;
vec3 nq;
vec3 dir;
float ao;
};
struct Ray {
vec3 origin;
vec3 dir;
};
struct Trace {
float at;
float cover;
};
const vec4 SHADOW = vec4(0.05, 0.1, 0.3, 1.0);
const bool MOONLIT = true;
const vec3 THUMBS[6] = vec3[6](vec3(0.7010475, 0.5842062, 0.40894437), vec3(-0.7941449, -0.37721884, 0.47648695), vec3(0.40406102, -0.62629455, 0.66670066), vec3(-0.41874564, 0.85743153, 0.29910403), vec3(0.5496154, 0.09993007, -0.8294196), vec3(-0.61913383, 0.099860296, -0.7789103));
const vec3 LIGHT = vec3(-0.42333376, 0.7196674, 0.55033386);
const vec3 NAVY = vec3(0.03, 0.075, 0.25);
layout(std140) uniform OrbBlock { Orb _group_0_binding_0; };
float pixel = 0.0;
mat3x3 toHead = mat3x3(0.0);
mat3x3 spinHead = mat3x3(0.0);
float scale = 0.0;
float sink = 0.0;
vec2 coord = vec2(0.0);
layout(location = 0) out vec4 _fs2p_location0;
float grow(vec3 b) {
float _e4 = _group_0_binding_0.gear.x;
return smoothstep(0.0, 1.0, ((_e4 * 1.9) - (0.9 * (0.5 + (0.5 * cos((atan(b.y, b.x) - 1.2)))))));
}
vec2 print(vec3 m, int thumb) {
vec3 d_2 = THUMBS[thumb];
if ((dot(m, d_2) < 0.2)) {
return vec2(9.0);
}
vec3 r_1 = normalize(cross(vec3(0.31, 0.92, 0.24), d_2));
return (vec2(dot(m, r_1), dot(m, cross(d_2, r_1))) * vec2(1.18, 0.88));
}
float pressed(vec3 m_1) {
float depth = 0.0;
int i = 0;
bool loop_init = true;
while(true) {
if (!loop_init) {
int _e26 = i;
i = (_e26 + 1);
}
loop_init = false;
int _e5 = i;
if ((_e5 < 6)) {
} else {
break;
}
{
int _e8 = i;
vec2 _e9 = print(m_1, _e8);
float r_2 = length(_e9);
float _e23 = depth;
depth = (_e23 + (smoothstep(0.4, 0.04, r_2) - (0.22 * smoothstep(0.16, 0.0, abs((r_2 - 0.43))))));
}
}
float _e28 = depth;
return _e28;
}
mat2x2 rot(float a) {
float c_4 = cos(a);
float s = sin(a);
return mat2x2(vec2(c_4, -(s)), vec2(s, c_4));
}
float eye(vec3 n, float side, vec2 look, float brow) {
vec2 e = vec2(0.0);
float w = 0.0;
float h = 0.0;
float _e7 = _group_0_binding_0.eye.z;
float a_6 = (side * _e7);
vec3 f_1 = normalize(vec3(sin(a_6), 0.05, cos(a_6)));
if ((dot(n, f_1) < 0.15)) {
return 9.0;
}
vec3 r_3 = normalize(cross(vec3(0.0, 1.0, 0.0), f_1));
mat2x2 _e24 = rot(brow);
e = (_e24 * vec2(dot(n, r_3), dot(n, cross(f_1, r_3))));
float _e34 = _group_0_binding_0.eye.x;
float _e40 = _group_0_binding_0.fx.x;
w = ((_e34 * look.x) * mix(1.14, 1.0, clamp(_e40, 0.0, 1.0)));
float _e50 = _group_0_binding_0.eye.y;
float _e56 = _group_0_binding_0.fx.x;
h = max(((_e50 * look.y) * _e56), 0.02);
float _e61 = h;
float _e62 = w;
if ((_e61 < _e62)) {
vec2 _e64 = e;
e = _e64.yx;
float t_1 = w;
float _e67 = h;
w = _e67;
h = t_1;
}
float _e70 = e.y;
float _e71 = w;
float _e72 = h;
float _e74 = h;
float _e75 = w;
float _e78 = e.y;
e.y = (_e78 - clamp(_e70, (_e71 - _e72), (_e74 - _e75)));
vec2 _e80 = e;
float _e82 = w;
return (length(_e80) - _e82);
}
float eyes(vec3 n_1) {
float _e4 = _group_0_binding_0.eye.x;
if ((_e4 < 0.004)) {
return 9.0;
}
vec4 _e11 = _group_0_binding_0.look;
float _e16 = _group_0_binding_0.brow.x;
float _e17 = eye(n_1, -1.0, _e11.xy, _e16);
vec4 _e21 = _group_0_binding_0.look;
float _e26 = _group_0_binding_0.brow.y;
float _e27 = eye(n_1, 1.0, _e21.zw, _e26);
return min(_e17, _e27);
}
float noise(vec3 x) {
vec3 f = vec3(0.0);
vec3 i_4 = floor(x);
f = fract(x);
vec3 _e4 = f;
vec3 _e5 = f;
vec3 _e7 = f;
f = ((_e4 * _e5) * (vec3(3.0) - (2.0 * _e7)));
vec3 a_7 = (fract(((i_4 * 0.3183099) + vec3(0.1))) * 17.0);
vec3 b_7 = (fract((((i_4 + vec3(1.0)) * 0.3183099) + vec3(0.1))) * 17.0);
vec4 X = vec4(a_7.x, b_7.x, a_7.x, b_7.x);
vec4 Y = vec4(a_7.y, a_7.y, b_7.y, b_7.y);
vec4 P = (X * Y);
vec4 S = (X + Y);
vec4 g_1 = fract(((P * a_7.z) * (S + vec4(a_7.z))));
vec4 h_5 = fract(((P * b_7.z) * (S + vec4(b_7.z))));
float _e66 = f.x;
vec4 m_2 = mix(vec4(g_1.xz, h_5.xz), vec4(g_1.yw, h_5.yw), _e66);
float _e71 = f.y;
vec2 k_2 = mix(m_2.xz, m_2.yw, _e71);
float _e76 = f.z;
return mix(k_2.x, k_2.y, _e76);
}
float shape(vec3 q, vec3 b_1) {
vec3 n_2 = normalize(q);
float _e3 = eyes(n_2);
float _e6 = _group_0_binding_0.time;
float tick = (floor((_e6 * 6.0)) * 0.37);
float _e16 = _group_0_binding_0.seed;
float _e23 = noise((((q * 1.3) + vec3(_e16)) + vec3((tick * 0.06))));
float _e32 = _group_0_binding_0.seed;
float _e39 = noise((((q * 3.1) + vec3(_e32)) + vec3((tick * 0.05))));
float lumps = ((0.05 * (_e23 - 0.5)) + (0.034 * (_e39 - 0.5)));
float _e49 = pressed(n_2);
return (((((length(q) - 1.0) + lumps) + (0.046 * _e49)) + (0.034 * smoothstep(0.05, 0.0, _e3))) - (0.04 * smoothstep(0.004, -0.085, _e3)));
}
float whorls(vec3 q_1) {
float h_1 = 0.0;
int i_1 = 0;
vec3 m_3 = normalize(q_1);
bool loop_init_1 = true;
while(true) {
if (!loop_init_1) {
int _e58 = i_1;
i_1 = (_e58 + 1);
}
loop_init_1 = false;
int _e6 = i_1;
if ((_e6 < 6)) {
} else {
break;
}
{
int _e9 = i_1;
vec2 _e10 = print(m_3, _e9);
float r_4 = length(_e10);
if ((r_4 > 0.5)) {
continue;
}
int _e14 = i_1;
float turn = float(_e14);
float _e30 = noise(vec3((_e10 * 7.0), (turn * 5.0)));
float w_1 = (length(((_e10 + vec2(0.03, 0.11)) * vec2(1.0, 0.72))) + (0.022 * (_e30 - 0.5)));
float _e49 = noise(((q_1 * 5.0) + vec3(turn)));
float _e55 = h_1;
h_1 = (_e55 + (((sin((w_1 * 118.0)) * 0.003) * smoothstep(0.4, 0.2, r_4)) * (0.45 + (0.55 * _e49))));
}
}
float _e60 = h_1;
return _e60;
}
float hash(vec3 v) {
vec3 p_5 = (fract(((v * 0.3183099) + vec3(0.1))) * 17.0);
return fract((((p_5.x * p_5.y) * p_5.z) * ((p_5.x + p_5.y) + p_5.z)));
}
float relief(vec3 q_2, float fine) {
float h_2 = 0.0;
float _e7 = noise(((q_2 * 5.2) + vec3(3.0)));
float _e14 = noise((q_2 * 11.0));
h_2 = ((0.026 * (_e7 - 0.5)) + (0.012 * (_e14 - 0.5)));
if ((fine > 0.0)) {
float _e41 = noise(vec3(((q_2.x * 3.0) + (q_2.y * 2.0)), ((q_2.y * 34.0) - (q_2.x * 11.0)), (q_2.z * 3.0)));
float _e42 = whorls(q_2);
float _e45 = noise((q_2 * 27.0));
float _e53 = noise((q_2 * 61.0));
float _e69 = noise(((q_2 * 2.3) + vec3(8.0)));
float _e76 = h_2;
h_2 = (_e76 + (fine * (((_e42 + (0.0055 * (_e45 - 0.5))) + (0.0026 * (_e53 - 0.5))) - ((0.0045 * smoothstep(0.7, 0.95, _e41)) * smoothstep(0.45, 0.7, _e69)))));
}
vec3 g_2 = (q_2 * 8.5);
vec3 cell = floor(g_2);
float _e84 = hash((cell + vec3(5.0)));
if ((_e84 > 0.8)) {
float _e90 = hash(cell);
float _e94 = hash((cell + vec3(31.7)));
float _e98 = hash((cell + vec3(77.3)));
vec3 pit = ((cell + vec3(0.3)) + (0.4 * vec3(_e90, _e94, _e98)));
float _e106 = hash((cell + vec3(2.0)));
float _e117 = h_2;
h_2 = (_e117 - (0.011 * smoothstep((0.16 + (0.16 * _e106)), 0.03, length((g_2 - pit)))));
}
float _e119 = h_2;
return _e119;
}
vec4 shade(Hit h_3) {
vec3 slope = vec3(0.0);
float lit = 0.0;
vec3 col = vec3(0.0);
float _e2 = pixel;
float fine_1 = smoothstep(0.034, 0.012, _e2);
float _e8 = eyes(normalize(h_3.q));
float _e12 = noise((h_3.q * 18.0));
float ink = (1.0 - smoothstep(-0.008, 0.01, (_e8 + ((_e12 - 0.5) * 0.012))));
vec2 e_2 = vec2(0.0045, -0.0045);
float _e30 = relief((h_3.q + e_2.xyy), fine_1);
float _e36 = relief((h_3.q + e_2.yyx), fine_1);
float _e43 = relief((h_3.q + e_2.yxy), fine_1);
float _e50 = relief((h_3.q + e_2.xxx), fine_1);
slope = (((((e_2.xyy * _e30) + (e_2.yyx * _e36)) + (e_2.yxy * _e43)) + (e_2.xxx * _e50)) / vec3(((4.0 * e_2.x) * e_2.x)));
vec3 _e62 = slope;
vec3 _e66 = slope;
slope = (_e66 - (h_3.nq * dot(_e62, h_3.nq)));
mat3x3 _e69 = toHead;
vec3 _e72 = slope;
vec3 n_3 = normalize((transpose(_e69) * normalize((h_3.nq - (_e72 * mix(1.0, 0.45, ink))))));
lit = clamp(((dot(n_3, LIGHT) + 0.42) / 1.42), 0.0, 1.0);
float _e89 = lit;
float _e90 = lit;
float _e91 = lit;
float _e93 = lit;
lit = mix(_e89, ((_e90 * _e91) * (3.0 - (2.0 * _e93))), 0.35);
vec3 base = mix(vec3(0.42, 0.605, 0.915), vec3(0.0435, 0.10875001, 0.3625), ink);
float _e118 = lit;
col = ((base * mix(vec3(0.4, 0.48, 0.76), vec3(1.24, 1.19, 1.1), _e118)) * mix(vec3(0.5, 0.56, 0.8), vec3(1.0), clamp((h_3.ao * 1.05), 0.0, 1.0)));
float _e148 = lit;
vec3 _e154 = col;
col = (_e154 + (((base * vec3(0.3, 0.36, 0.42)) * pow((1.0 - clamp(dot(-(h_3.dir), n_3), 0.0, 1.0)), 2.5)) * (0.35 + (0.65 * _e148))));
float shine = clamp(dot(reflect(h_3.dir, n_3), LIGHT), 0.0, 1.0);
vec3 _e179 = col;
col = (_e179 + ((vec3(0.92, 0.96, 1.0) * ((0.1 * pow(shine, 5.0)) + (0.035 * pow(shine, 26.0)))) * mix(1.0, 0.8, ink)));
vec3 _e181 = col;
return vec4(_e181, 1.0);
}
vec3 noise3_(vec3 x_1, vec2 gap) {
float _e2 = noise(x_1);
float _e6 = noise((x_1 + vec3(gap.x)));
float _e10 = noise((x_1 + vec3(gap.y)));
return vec3(_e2, _e6, _e10);
}
float fbm(vec3 p) {
float _e1 = noise(p);
float _e9 = noise(((p * 2.03) + vec3(7.0)));
float _e18 = noise(((p * 4.1) + vec3(3.0)));
return (((_e1 * 0.55) + (_e9 * 0.28)) + (_e18 * 0.17));
}
float smin(float a_1, float b_2, float k) {
float h_6 = (max((k - abs((a_1 - b_2))), 0.0) / k);
return (min(a_1, b_2) - (((h_6 * h_6) * k) * 0.25));
}
float cogs(vec3 b_3) {
float a_2 = 0.0;
float l_2 = length(b_3.xy);
float _e9 = _group_0_binding_0.gear.y;
a_2 = ((atan(b_3.y, b_3.x) + _e9) + 0.5236);
float _e14 = a_2;
float _e15 = a_2;
a_2 = ((_e14 - (1.0472 * floor((_e15 / 1.0472)))) - 0.5236);
float _e24 = a_2;
float _e26 = a_2;
vec2 v_1 = (l_2 * vec2(cos(_e24), abs(sin(_e26))));
vec2 k_3 = vec2((abs((v_1.x - 0.8)) - 0.18), ((v_1.y - 0.215) + (0.16 * (v_1.x - 0.8))));
float t_2 = ((length(max(k_3, vec2(0.0))) + min(max(k_3.x, k_3.y), 0.0)) - 0.045);
float _e62 = smin((l_2 - 0.76), t_2, 0.07);
float z = (length(vec3(b_3.xy, (abs(b_3.z) + 0.38))) - 1.24);
float h_7 = (max((0.16 - abs((_e62 - z))), 0.0) / 0.16);
return (max(_e62, z) + ((h_7 * h_7) * 0.04));
}
vec3 toBody(vec3 at) {
vec3 p_1 = vec3(0.0);
p_1 = at;
float _e6 = _group_0_binding_0.body.z;
float _e9 = p_1.y;
p_1.y = (_e9 + (1.0 - _e6));
float _e14 = _group_0_binding_0.body.w;
mat2x2 _e16 = rot(-(_e14));
vec3 _e17 = p_1;
vec2 leaned = (_e16 * _e17.xy);
float _e24 = _group_0_binding_0.wob.x;
float _e34 = p_1.z;
p_1 = vec3((leaned.x - (((_e24 * leaned.y) * leaned.y) * 0.16)), leaned.y, _e34);
vec3 _e36 = p_1;
vec4 _e39 = _group_0_binding_0.body;
p_1 = (_e36 / _e39.xyx);
float _e44 = sink;
float _e47 = p_1.y;
p_1.y = (_e47 - (1.0 - _e44));
vec3 _e49 = p_1;
return _e49;
}
float smax(float a_3, float b_4, float k_1) {
float _e5 = smin(-(a_3), -(b_4), k_1);
return -(_e5);
}
vec3 ramp(vec3 a_4, vec3 b_5, vec3 c, vec3 d, float at_1) {
float t_3 = (clamp(at_1, 0.0, 1.0) * 3.0);
if ((t_3 < 1.0)) {
return mix(a_4, b_5, t_3);
}
if ((t_3 < 2.0)) {
return mix(b_5, c, (t_3 - 1.0));
}
return mix(c, d, (t_3 - 2.0));
}
float window(vec3 r) {
float pane = ((smoothstep(0.56, 0.7, r.y) * smoothstep(0.97, 0.88, r.y)) * smoothstep(0.52, 0.36, abs((r.x + 0.34))));
float lamp = smoothstep(0.95, 0.98, dot(r, vec3(0.7644708, 0.20385888, 0.6115766)));
return (((pane * 0.85) + (0.4 * lamp)) + (0.14 * smoothstep(-0.2, 1.0, r.y)));
}
float inked(float e_1) {
return (1.0 - smoothstep(-0.006, 0.01, e_1));
}
float cubed() {
float _e3 = _group_0_binding_0.form.x;
float _e8 = _group_0_binding_0.gear.x;
return (clamp(_e3, 0.0, 1.0) * (1.0 - _e8));
}
float peak(vec3 q_3) {
vec4 d_1 = vec4(0.0);
d_1 = max(vec4(((0.8 * abs(q_3.x)) + (0.45 * q_3.y)), ((0.8 * abs(q_3.z)) + (0.45 * q_3.y)), (-0.8 * q_3.y), (0.52 * q_3.y)), vec4(0.0001));
vec4 _e28 = d_1;
vec4 _e29 = d_1;
d_1 = (_e29 * _e28);
vec4 _e31 = d_1;
vec4 _e32 = d_1;
d_1 = (_e32 * _e31);
vec4 _e34 = d_1;
vec4 _e35 = d_1;
d_1 = (_e35 * _e34);
float _e38 = d_1.x;
float _e40 = d_1.y;
float _e43 = d_1.z;
float _e46 = d_1.w;
return (pow((((_e38 + _e40) + _e43) + _e46), 0.125) / ((0.565 * length(q_3)) + 0.0001));
}
float boxy(vec3 q_4) {
vec3 a_5 = vec3(0.0);
float form_1 = _group_0_binding_0.form.x;
if ((abs(form_1) < 0.001)) {
return 1.0;
}
if ((form_1 < 0.0)) {
float _e11 = peak(q_4);
float _e16 = _group_0_binding_0.gear.x;
return mix(1.0, _e11, (-(form_1) * (1.0 - _e16)));
}
a_5 = (abs(q_4) + vec3(0.0001));
float _e28 = a_5.x;
float _e30 = a_5.y;
float _e32 = a_5.z;
float m_4 = max(_e28, max(_e30, _e32));
vec3 _e35 = a_5;
a_5 = (_e35 / vec3(m_4));
vec3 _e38 = a_5;
vec3 _e39 = a_5;
vec3 _e41 = a_5;
a_5 = (_e41 * (_e38 * _e39));
vec3 _e43 = a_5;
vec3 _e44 = a_5;
a_5 = (_e44 * _e43);
float _e47 = a_5.x;
float _e49 = a_5.y;
float _e52 = a_5.z;
float l_3 = (m_4 * pow(((_e47 + _e49) + _e52), 0.16667));
float _e66 = _group_0_binding_0.gear.x;
return mix(1.0, (l_3 / ((0.865 * length(q_4)) + 0.0001)), (form_1 * (1.0 - _e66)));
}
void setup() {
float gear = _group_0_binding_0.gear.x;
float _e8 = _group_0_binding_0.form.x;
float _e17 = _group_0_binding_0.form.x;
sink = ((((_e8 > 0.0) ? 0.135 : -0.3) * _e17) * (1.0 - gear));
vec4 _e24 = _group_0_binding_0.head;
vec4 c_5 = cos(_e24);
vec4 _e28 = _group_0_binding_0.head;
vec4 s_1 = sin(_e28);
mat3x3 yaw = mat3x3(vec3(c_5.x, 0.0, s_1.x), vec3(0.0, 1.0, 0.0), vec3(-(s_1.x), 0.0, c_5.x));
mat3x3 pitch = mat3x3(vec3(1.0, 0.0, 0.0), vec3(0.0, c_5.y, -(s_1.y)), vec3(0.0, s_1.y, c_5.y));
mat3x3 roll = mat3x3(vec3(c_5.z, -(s_1.z), 0.0), vec3(s_1.z, c_5.z, 0.0), vec3(0.0, 0.0, 1.0));
toHead = ((roll * transpose(pitch)) * yaw);
float _e79 = _group_0_binding_0.head.w;
if ((_e79 != 0.0)) {
vec3 k_4 = vec3(-0.19081, 0.98163, 0.0);
float t_4 = (1.0 - c_5.w);
mat3x3 _e129 = toHead;
toHead = (_e129 * mat3x3(vec3((((t_4 * k_4.x) * k_4.x) + c_5.w), ((t_4 * k_4.x) * k_4.y), (s_1.w * k_4.y)), vec3(((t_4 * k_4.x) * k_4.y), (((t_4 * k_4.y) * k_4.y) + c_5.w), (-(s_1.w) * k_4.x)), vec3((-(s_1.w) * k_4.y), (s_1.w * k_4.x), c_5.w)));
}
float _e133 = _group_0_binding_0.roll;
float rc = cos(_e133);
float _e137 = _group_0_binding_0.roll;
float rs = sin(_e137);
spinHead = mat3x3(vec3(rc, rs, 0.0), vec3(-(rs), rc, 0.0), vec3(0.0, 0.0, 1.0));
mat3x3 _e152 = spinHead;
mat3x3 _e153 = toHead;
toHead = (_e153 * _e152);
float _e159 = _group_0_binding_0.body.x;
float _e163 = _group_0_binding_0.body.y;
float _e175 = _group_0_binding_0.form.x;
float _e184 = _group_0_binding_0.form.x;
scale = (((min(_e159, _e163) * 0.7) * (1.0 - (0.22 * gear))) * ((1.0 - (0.3 * clamp(_e175, 0.0, 1.0))) - (0.45 * clamp(-(_e184), 0.0, 1.0))));
return;
}
Ray camera() {
vec2 _e1 = coord;
vec2 _e6 = _group_0_binding_0.size;
float _e11 = _group_0_binding_0.size.y;
vec2 uv = (((_e1 * 2.0) - _e6) / vec2(_e11));
float _e18 = _group_0_binding_0.form.y;
float _e22 = _group_0_binding_0.size.y;
pixel = (16.83 / (_e18 * _e22));
vec3 origin = vec3(0.0, 0.5, 8.5);
vec3 f_2 = normalize((vec3(0.0, -0.02, 0.0) - origin));
vec3 r_5 = normalize(cross(f_2, vec3(0.0, 1.0, 0.0)));
float _e45 = _group_0_binding_0.form.y;
return Ray(origin, normalize((((f_2 * _e45) + (uv.x * r_5)) + (uv.y * cross(r_5, f_2)))));
}
float leave(Ray ray) {
float h_8 = _group_0_binding_0.body.y;
float _e8 = _group_0_binding_0.wob.x;
float b_8 = (((0.16 * _e8) * h_8) * h_8);
float _e16 = _group_0_binding_0.body.w;
mat2x2 _e17 = rot(_e16);
float _e19 = sink;
vec2 c_6 = (_e17 * vec2(b_8, (h_8 * (1.0 - _e19))));
float _e32 = _group_0_binding_0.body.z;
vec3 k_5 = (vec3(c_6.x, ((c_6.y - 1.0) + _e32), 0.0) - ray.origin);
float _e40 = _group_0_binding_0.reach;
float _e44 = _group_0_binding_0.body.x;
float _e52 = pixel;
float r_6 = (((_e40 * max(_e44, h_8)) + (4.0 * abs(b_8))) + (_e52 * 4.0));
float m_5 = dot(k_5, ray.dir);
float d_3 = (((r_6 * r_6) - dot(k_5, k_5)) + (m_5 * m_5));
return ((d_3 < 0.0) ? -1.0 : (m_5 + sqrt(max(d_3, 0.0))));
}
float ground(Ray ray_1) {
float t_5 = ((-1.02 - ray_1.origin.y) / ray_1.dir.y);
if ((t_5 < 0.0)) {
return 0.0;
}
vec3 g_3 = (ray_1.origin + (ray_1.dir * t_5));
float _e18 = _group_0_binding_0.body.z;
float h_9 = max(_e18, 0.0);
float _e25 = _group_0_binding_0.body.x;
vec2 e_3 = (g_3.xz / vec2((_e25 * (0.95 + (h_9 * 0.3))), (0.8 + (h_9 * 0.3))));
return ((exp((-(dot(e_3, e_3)) * 2.4)) * 0.3) / (1.0 + (h_9 * 2.2)));
}
float form(vec3 q_5, vec3 b_6) {
float _e2 = boxy(q_5);
float _e5 = shape((q_5 * _e2), (b_6 * _e2));
float _e9 = _group_0_binding_0.gear.x;
if ((_e9 <= 0.001)) {
return _e5;
}
float _e12 = cogs(b_6);
float _e23 = grow(b_6);
return mix(_e5, (_e12 + (clamp(((_e5 - length(b_6)) + 1.0), -0.13, 0.26) * 0.62)), _e23);
}
float map(vec3 p_2) {
vec3 _e1 = toBody(p_2);
mat3x3 _e3 = toHead;
float _e5 = form((_e3 * _e1), _e1);
float _e7 = scale;
return (_e5 * _e7);
}
vec3 normal(vec3 p_3) {
vec2 e_4 = vec2(0.004, -0.004);
float _e7 = map((p_3 + e_4.xyy));
float _e12 = map((p_3 + e_4.yyx));
float _e18 = map((p_3 + e_4.yxy));
float _e24 = map((p_3 + e_4.xxx));
return normalize(((((e_4.xyy * _e7) + (e_4.yyx * _e12)) + (e_4.yxy * _e18)) + (e_4.xxx * _e24)));
}
Hit surface(vec3 p_4, vec3 dir) {
vec3 _e2 = normal(p_4);
vec3 _e3 = toBody(p_4);
mat3x3 _e5 = toHead;
vec3 q_6 = (_e5 * _e3);
float _e7 = boxy(q_6);
float _e11 = map((p_4 + (_e2 * 0.16)));
float _e13 = scale;
float _e22 = map((p_4 + (_e2 * 0.4)));
float _e24 = scale;
float ao = clamp((((_e11 / (0.16 * _e13)) * 0.6) + ((_e22 / (0.4 * _e24)) * 0.4)), 0.0, 1.0);
mat3x3 _e35 = toHead;
return Hit(p_4, (q_6 * _e7), (_e3 * _e7), _e2, (_e35 * _e2), dir, ao);
}
Trace trace(Ray ray_2) {
float t = 6.6;
float nearest = 1000.0;
float at_2 = 0.0;
int i_2 = 0;
float _e1 = leave(ray_2);
float end = min(_e1, 10.8);
float _e8 = t;
at_2 = _e8;
bool loop_init_2 = true;
while(true) {
if (!loop_init_2) {
int _e35 = i_2;
i_2 = (_e35 + 1);
}
loop_init_2 = false;
int _e12 = i_2;
float _e15 = t;
if (((_e12 < 72) && (_e15 <= end))) {
} else {
break;
}
{
float _e20 = t;
float _e23 = map((ray_2.origin + (ray_2.dir * _e20)));
float _e24 = nearest;
if ((_e23 < _e24)) {
nearest = _e23;
float _e26 = t;
at_2 = _e26;
}
if ((_e23 < 0.0016)) {
float _e29 = t;
return Trace(_e29, 1.0);
}
float _e32 = t;
t = (_e32 + _e23);
}
}
float _e37 = at_2;
float _e39 = pixel;
float _e42 = nearest;
return Trace(_e37, (1.0 - smoothstep(0.0, (_e39 * 1.3), _e42)));
}
vec4 moonlit(vec4 c_1, Hit h_4) {
float lum = dot(c_1.xyz, vec3(0.3, 0.59, 0.11));
float rim = ((pow((1.0 - clamp(dot(h_4.n, -(h_4.dir)), 0.0, 1.0)), 2.4) * smoothstep(0.8, 0.25, lum)) * smoothstep(0.0, 0.15, (c_1.z - c_1.x)));
return vec4(mix(c_1.xyz, vec3(0.6, 0.79, 1.0), ((rim * 0.85) * c_1.w)), c_1.w);
}
vec4 paint() {
vec4 c_2 = vec4(0.0);
Ray _e0 = camera();
float _e1 = ground(_e0);
float shadow = (_e1 * 1.0);
vec4 floor_ = vec4((vec3(0.05, 0.1, 0.3) * shadow), shadow);
Trace _e10 = trace(_e0);
if ((_e10.cover <= 0.0)) {
return floor_;
}
Hit _e20 = surface((_e0.origin + (_e0.dir * _e10.at)), _e0.dir);
vec4 _e21 = shade(_e20);
c_2 = _e21;
float _e27 = _group_0_binding_0.fx.z;
if ((MOONLIT && (_e27 > 0.5))) {
vec4 _e31 = c_2;
vec4 _e32 = moonlit(_e31, _e20);
c_2 = _e32;
}
float _e34 = c_2.w;
float a_8 = (_e34 * _e10.cover);
vec4 _e37 = c_2;
return (vec4((_e37.xyz * a_8), a_8) + (floor_ * (1.0 - a_8)));
}
vec3 gamut(float l, vec2 ab) {
vec3 g = vec3(0.0);
g = vec3(((l + (0.3963 * ab.x)) + (0.2158 * ab.y)), ((l - (0.1056 * ab.x)) - (0.0639 * ab.y)), ((l - (0.0895 * ab.x)) - (1.2915 * ab.y)));
vec3 _e28 = g;
vec3 _e29 = g;
vec3 _e31 = g;
g = ((_e28 * _e29) * _e31);
vec3 _e33 = g;
vec3 _e39 = g;
vec3 _e45 = g;
return vec3(dot(_e33, vec3(4.0767, -3.3077, 0.231)), dot(_e39, vec3(-1.2684, 2.6098, -0.3413)), dot(_e45, vec3(-0.0042, -0.7034, 1.7076)));
}
bool fits(vec3 u) {
return ((min(u.x, min(u.y, u.z)) > -0.004) && (max(u.x, max(u.y, u.z)) < 1.004));
}
vec3 tinted(vec3 c_3) {
float l_1 = 0.0;
vec3 u_1 = vec3(0.0);
float lo = 0.0;
float hi = 1.0;
int i_3 = 0;
vec3 k_6 = pow(clamp(c_3, vec3(0.0), vec3(1.0)), vec3(2.2));
vec3 m_6 = pow(vec3(dot(k_6, vec3(0.4122, 0.5363, 0.0515)), dot(k_6, vec3(0.2119, 0.6807, 0.1074)), dot(k_6, vec3(0.0883, 0.2817, 0.63))), vec3(0.33333334));
l_1 = dot(m_6, vec3(0.2105, 0.7936, -0.0041));
vec2 ab_1 = vec2(dot(m_6, vec3(1.978, -2.4286, 0.4506)), dot(m_6, vec3(0.0259, 0.7828, -0.8087)));
float w_2 = smoothstep(0.015, -0.03, ab_1.y);
float _e48 = _group_0_binding_0.tint.x;
float _e52 = _group_0_binding_0.tint.w;
float _e53 = l_1;
mat2x2 _e60 = rot((_e48 - (_e52 * max(0.0, (0.62 - _e53)))));
float _e66 = _group_0_binding_0.tint.y;
vec2 turned = ((transpose(_e60) * ab_1) * _e66);
float _e68 = l_1;
float _e69 = l_1;
float _e75 = _group_0_binding_0.tint.z;
float _e77 = l_1;
l_1 = mix(_e68, pow(max(_e69, 0.001), _e75), smoothstep(0.15, 0.5, _e77));
float _e82 = l_1;
vec3 _e83 = gamut(_e82, turned);
u_1 = _e83;
vec3 _e85 = u_1;
bool _e86 = fits(_e85);
if (!(_e86)) {
bool loop_init_3 = true;
while(true) {
if (!loop_init_3) {
int _e107 = i_3;
i_3 = (_e107 + 1);
}
loop_init_3 = false;
int _e94 = i_3;
if ((_e94 < 9)) {
} else {
break;
}
{
float _e97 = lo;
float _e98 = hi;
float mid = ((_e97 + _e98) * 0.5);
float _e102 = l_1;
vec3 _e104 = gamut(_e102, (turned * mid));
bool _e105 = fits(_e104);
if (_e105) {
lo = mid;
} else {
hi = mid;
}
}
}
float _e109 = l_1;
float _e110 = lo;
vec3 _e112 = gamut(_e109, (turned * _e110));
u_1 = _e112;
}
vec3 _e113 = u_1;
return mix(c_3, pow(clamp(_e113, vec3(0.0), vec3(1.0)), vec3(0.45454547)), w_2);
}
vec4 painted(vec4 position_1) {
vec2 _e4 = _group_0_binding_0.origin;
vec2 at_3 = (position_1.xy - _e4);
float _e11 = _group_0_binding_0.size.y;
coord = vec2(at_3.x, (_e11 - at_3.y));
setup();
vec4 _e15 = paint();
float _e19 = _group_0_binding_0.tint.x;
float _e25 = _group_0_binding_0.tint.y;
if ((((_e19 == 0.0) && (_e25 == 1.0)) || (_e15.w <= 0.002))) {
return _e15;
}
vec3 _e37 = tinted((_e15.xyz / vec3(_e15.w)));
return vec4((_e37 * _e15.w), _e15.w);
}
void main() {
vec4 position = gl_FragCoord;
vec4 _e1 = painted(position);
_fs2p_location0 = _e1;
return;
}`}});var Wn={};H(Wn,{default:()=>ht});var ht,Yn=T(()=>{ht={fragment:`#version 300 es
precision highp float;
precision highp int;
struct Finish {
vec4 dots[3];
vec4 dye;
vec4 edge;
vec4 soft;
vec4 ball;
float size;
float em;
float middle;
float show;
float neck;
float crisp;
vec2 origin;
float form;
};
layout(std140) uniform FinishBlock { Finish _group_0_binding_0; };
uniform highp sampler2D _group_0_binding_1;
layout(location = 0) out vec4 _fs2p_location0;
vec4 sampled(vec2 at) {
float _e5 = _group_0_binding_0.size;
vec4 _e9 = textureLod(_group_0_binding_1, vec2((at / vec2(_e5))), 0.0);
return _e9;
}
vec4 over(vec4 top, vec4 under) {
return (top + (under * (1.0 - top.w)));
}
float norm(float a, float b) {
return pow(((pow(a, 8.0) + pow(b, 8.0)) + 1e-9), 0.125);
}
float bodyAt(vec2 u) {
float form = _group_0_binding_0.form;
if ((form > 0.0)) {
float _e11 = norm(abs(u.x), abs(u.y));
return mix(length(u), (_e11 / 0.93), form);
}
float _e33 = norm((max(((0.855 * abs(u.x)) - (0.519 * u.y)), 0.0) / 0.6), (max(u.y, 0.0) / 0.66));
return mix(length(u), _e33, -(form));
}
float dotsAt(vec2 p) {
float d = 9.0;
int i = 0;
bool loop_init = true;
while(true) {
if (!loop_init) {
int _e49 = i;
i = (_e49 + 1);
}
loop_init = false;
int _e5 = i;
if ((_e5 < 3)) {
} else {
break;
}
{
int _e10 = i;
vec4 blob = _group_0_binding_0.dots[_e10];
vec2 u_1 = ((p - blob.xy) / blob.zw);
float _e18 = bodyAt(u_1);
int _e19 = i;
float edge = ((((_e19 == 1) ? _e18 : length(u_1)) - 1.0) * min(blob.z, blob.w));
float _e31 = _group_0_binding_0.neck;
float k = max(_e31, 0.0001);
float _e34 = d;
float h = (max((k - abs((_e34 - edge))), 0.0) / k);
float _e41 = d;
d = (min(_e41, edge) - (((h * h) * k) * 0.25));
}
}
float _e51 = d;
return _e51;
}
vec4 dough(vec2 p_1) {
vec4 col = vec4(0.0);
float _e1 = dotsAt(p_1);
float _e4 = _group_0_binding_0.em;
float cover = clamp((0.5 - (_e1 * _e4)), 0.0, 1.0);
if ((cover <= 0.0)) {
return vec4(0.0);
}
vec4 _e15 = _group_0_binding_0.dye;
col = vec4(_e15.xyz, 1.0);
if ((max(abs(p_1.x), abs(p_1.y)) < 0.5)) {
float _e29 = _group_0_binding_0.size;
float _e34 = _group_0_binding_0.middle;
vec2 center = vec2((_e29 * 0.5), _e34);
float _e40 = _group_0_binding_0.em;
vec4 _e43 = sampled((center + ((p_1 * 0.4) * _e40)));
float _e47 = _group_0_binding_0.dye.w;
vec4 _e49 = col;
vec4 _e50 = over((_e43 * _e47), _e49);
col = _e50;
}
vec4 _e51 = col;
return (vec4(_e51.xyz, 1.0) * cover);
}
vec4 glow(vec4 c_1, vec2 at_1) {
vec3 col_1 = vec3(0.0);
float a_1 = 0.0;
float _e4 = _group_0_binding_0.size;
float _e9 = _group_0_binding_0.middle;
float _e12 = _group_0_binding_0.em;
float _e21 = _group_0_binding_0.em;
float r = (length((at_1 - vec2((_e4 * 0.5), (_e9 - (0.42 * _e12))))) / _e21);
float t = clamp(((r - 0.5) / 0.48), 0.0, 1.0);
vec4 _e30 = _group_0_binding_0.soft;
col_1 = _e30.xyz;
float _e37 = _group_0_binding_0.crisp;
if ((_e37 > 0.0)) {
vec4 _e42 = _group_0_binding_0.edge;
col_1 = _e42.xyz;
float _e46 = _group_0_binding_0.crisp;
float _e52 = _group_0_binding_0.em;
a_1 = clamp(((((t - _e46) * 0.48) * _e52) + 1.0), 0.0, 1.0);
} else {
float warm = clamp(((t - 0.45) / 0.35), 0.0, 1.0);
vec4 _e64 = _group_0_binding_0.soft;
vec4 _e68 = _group_0_binding_0.edge;
col_1 = mix(_e64.xyz, _e68.xyz, warm);
float _e90 = _group_0_binding_0.edge.w;
a_1 = ((mix(mix(0.0, 0.3, clamp((t / 0.45), 0.0, 1.0)), 0.72, warm) + (0.23 * clamp(((t - 0.8) / 0.2), 0.0, 1.0))) * _e90);
}
vec3 _e93 = col_1;
float _e96 = a_1;
return vec4(mix(c_1.xyz, (_e93 * c_1.w), _e96), c_1.w);
}
void main() {
vec4 position = gl_FragCoord;
vec4 c = vec4(0.0);
vec2 _e4 = _group_0_binding_0.origin;
vec2 at_2 = (position.xy - _e4);
float _e8 = _group_0_binding_0.size;
float half_ = (_e8 * 0.5);
float _e14 = _group_0_binding_0.ball.z;
float _e17 = _group_0_binding_0.em;
float _e22 = _group_0_binding_0.middle;
vec2 center_1 = vec2((half_ + (_e14 * _e17)), _e22);
float _e29 = _group_0_binding_0.show;
if ((_e29 > 0.0)) {
float _e34 = _group_0_binding_0.middle;
float _e39 = _group_0_binding_0.em;
vec4 _e42 = dough(((at_2 - vec2(half_, _e34)) / vec2(_e39)));
float _e45 = _group_0_binding_0.show;
c = (_e42 * _e45);
}
float _e50 = _group_0_binding_0.ball.w;
if ((_e50 > 0.003)) {
vec4 _e56 = _group_0_binding_0.ball;
float _e61 = _group_0_binding_0.middle;
vec2 p_2 = (((at_2 - center_1) / _e56.xy) + vec2(half_, _e61));
float _e70 = _group_0_binding_0.size;
if ((all(greaterThan(p_2, vec2(0.0))) && all(lessThan(p_2, vec2(_e70))))) {
vec4 _e75 = sampled(p_2);
float _e79 = _group_0_binding_0.ball.w;
vec4 _e81 = c;
vec4 _e82 = over((_e75 * _e79), _e81);
c = _e82;
}
}
float _e86 = _group_0_binding_0.edge.w;
if ((_e86 <= 0.004)) {
vec4 _e89 = c;
_fs2p_location0 = _e89;
return;
}
vec4 _e90 = c;
vec4 _e91 = glow(_e90, at_2);
_fs2p_location0 = _e91;
return;
}`}});var Xn={};H(Xn,{default:()=>gt});var gt,Vn=T(()=>{gt={fragment:`#version 300 es
precision highp float;
precision highp int;
struct Orb {
vec4 head;
vec4 body;
vec4 fx;
vec4 eye;
vec4 look;
vec4 tint;
vec3 wob;
float reach;
vec3 motion;
float roll;
vec2 gear;
vec2 brow;
vec2 form;
vec2 size;
vec4 pupils;
vec3 cloth;
float time;
float seed;
float slack;
vec2 origin;
};
struct Hit {
vec3 p;
vec3 q;
vec3 b;
vec3 n;
vec3 nq;
vec3 dir;
float ao;
};
struct Ray {
vec3 origin;
vec3 dir;
};
struct Trace {
float at;
float cover;
};
const vec4 SHADOW = vec4(0.05, 0.1, 0.3, 1.0);
const bool MOONLIT = true;
const vec3 LIGHT = vec3(-0.42333376, 0.7196674, 0.55033386);
const vec3 NAVY = vec3(0.03, 0.075, 0.25);
layout(std140) uniform OrbBlock { Orb _group_0_binding_0; };
mat3x3 spinHead = mat3x3(0.0);
mat3x3 toHead = mat3x3(0.0);
float scale = 0.0;
float pixel = 0.0;
float sink = 0.0;
vec2 coord = vec2(0.0);
layout(location = 0) out vec4 _fs2p_location0;
float grow(vec3 b) {
float _e4 = _group_0_binding_0.gear.x;
return _e4;
}
float front() {
mat3x3 _e1 = spinHead;
mat3x3 _e3 = toHead;
vec3 f_1 = (_e1 * (transpose(_e3) * vec3(0.0, 0.0, 1.0)));
return atan(f_1.x, f_1.z);
}
float drape(float turn, float y, float low) {
float _e6 = _group_0_binding_0.cloth.x;
float _e11 = _group_0_binding_0.time;
float w_1 = ((turn - (_e6 * low)) + ((0.3 * sin((((_e11 * 0.9) + (y * 2.6)) + turn))) * low));
float a_7 = sin(((w_1 * 3.0) + 0.4));
float _e39 = _group_0_binding_0.time;
float c_4 = ((sin(((w_1 * 5.0) + 0.9)) * 0.6) + (0.4 * sin(((w_1 * 2.0) + (_e39 * 0.7)))));
return ((0.62 * (1.0 - (2.0 * sqrt(((a_7 * a_7) + 0.03))))) + (0.38 * (1.0 - (2.0 * sqrt(((c_4 * c_4) + 0.05))))));
}
float smin(float a, float b_1, float k) {
float h_3 = (max((k - abs((a - b_1))), 0.0) / k);
return (min(a, b_1) - (((h_3 * h_3) * k) * 0.25));
}
float smax(float a_1, float b_2, float k_1) {
float _e5 = smin(-(a_1), -(b_2), k_1);
return -(_e5);
}
float shape(vec3 q, vec3 body) {
float time = _group_0_binding_0.time;
mat3x3 _e6 = spinHead;
vec3 b_6 = (_e6 * body);
float low_1 = smoothstep(0.22, -0.85, b_6.y);
float hang = (low_1 * low_1);
float _e16 = _group_0_binding_0.cloth.z;
vec3 c_5 = (b_6 - vec3(((_e16 * hang) + ((0.045 * sin(((time * 1.4) + (b_6.y * 3.0)))) * low_1)), 0.0, ((0.035 * sin((((time * 1.1) + (b_6.y * 2.4)) + 1.0))) * low_1)));
float _e47 = front();
float turn_1 = (atan(c_5.x, c_5.z) - _e47);
float rim = smoothstep(0.1, 0.6, length(c_5.xz));
float _e55 = drape(turn_1, b_6.y, low_1);
float fold = (_e55 * rim);
float _e60 = _group_0_binding_0.cloth.y;
float wide = (((0.8 + ((0.1 + _e60) * hang)) + ((0.085 * low_1) * fold)) + (((0.012 * rim) * smoothstep(0.75, 0.2, b_6.y)) * sin(((turn_1 * 4.0) + (b_6.y * 5.0)))));
float _e89 = _group_0_binding_0.cloth.y;
float hem = ((((-0.8 + (_e89 * 0.45)) - (0.1 * fold)) - ((0.055 * rim) * sin(((time * 1.7) + (turn_1 * 2.0))))) - ((0.035 * rim) * sin(((time * 2.3) - (turn_1 * 3.0)))));
float _e130 = smax((length(vec3(c_5.x, max((c_5.y - 0.17), 0.0), c_5.z)) - wide), (hem - c_5.y), 0.1);
return _e130;
}
vec3 face(vec3 q_1, vec3 body_1) {
float d = 0.0;
mat3x3 _e3 = spinHead;
vec3 b_7 = (_e3 * body_1);
float _e5 = front();
d = (atan(b_7.x, b_7.z) - _e5);
float _e11 = d;
float _e19 = d;
d = (_e19 - (6.28318 * floor(((_e11 / 6.28318) + 0.5))));
float up = asin(clamp(((b_7.y - 0.17) / 0.82), 0.0, 1.0));
float lat = clamp(((min(b_7.y, 0.17) / 0.82) + up), -1.5, 1.5);
float _e39 = d;
d = (_e5 + clamp(((_e39 * cos(up)) / max(cos(lat), 0.35)), -3.14159, 3.14159));
float _e50 = d;
float _e55 = d;
vec3 m = vec3((sin(_e50) * cos(lat)), sin(lat), (cos(_e55) * cos(lat)));
mat3x3 _e61 = toHead;
mat3x3 _e63 = spinHead;
float _e71 = _group_0_binding_0.gear.x;
return normalize(mix((_e61 * (transpose(_e63) * m)), normalize(q_1), _e71));
}
float noise(vec3 x) {
vec3 f = vec3(0.0);
vec3 i_2 = floor(x);
f = fract(x);
vec3 _e4 = f;
vec3 _e5 = f;
vec3 _e7 = f;
f = ((_e4 * _e5) * (vec3(3.0) - (2.0 * _e7)));
vec3 a_8 = (fract(((i_2 * 0.3183099) + vec3(0.1))) * 17.0);
vec3 b_8 = (fract((((i_2 + vec3(1.0)) * 0.3183099) + vec3(0.1))) * 17.0);
vec4 X = vec4(a_8.x, b_8.x, a_8.x, b_8.x);
vec4 Y = vec4(a_8.y, a_8.y, b_8.y, b_8.y);
vec4 P = (X * Y);
vec4 S = (X + Y);
vec4 g_1 = fract(((P * a_8.z) * (S + vec4(a_8.z))));
vec4 h_4 = fract(((P * b_8.z) * (S + vec4(b_8.z))));
float _e66 = f.x;
vec4 m_1 = mix(vec4(g_1.xz, h_4.xz), vec4(g_1.yw, h_4.yw), _e66);
float _e71 = f.y;
vec2 k_2 = mix(m_1.xz, m_1.yw, _e71);
float _e76 = f.z;
return mix(k_2.x, k_2.y, _e76);
}
vec3 ramp(vec3 a_2, vec3 b_3, vec3 c, vec3 d_1, float at) {
float t_1 = (clamp(at, 0.0, 1.0) * 3.0);
if ((t_1 < 1.0)) {
return mix(a_2, b_3, t_1);
}
if ((t_1 < 2.0)) {
return mix(b_3, c, (t_1 - 1.0));
}
return mix(c, d_1, (t_1 - 2.0));
}
mat2x2 rot(float a_3) {
float c_6 = cos(a_3);
float s = sin(a_3);
return mat2x2(vec2(c_6, -(s)), vec2(s, c_6));
}
float eye(vec3 n, float side, vec2 look, float brow) {
vec2 e = vec2(0.0);
float w = 0.0;
float h = 0.0;
float _e7 = _group_0_binding_0.eye.z;
float a_9 = (side * _e7);
vec3 f_2 = normalize(vec3(sin(a_9), 0.05, cos(a_9)));
if ((dot(n, f_2) < 0.15)) {
return 9.0;
}
vec3 r_1 = normalize(cross(vec3(0.0, 1.0, 0.0), f_2));
mat2x2 _e24 = rot(brow);
e = (_e24 * vec2(dot(n, r_1), dot(n, cross(f_2, r_1))));
float _e34 = _group_0_binding_0.eye.x;
float _e40 = _group_0_binding_0.fx.x;
w = ((_e34 * look.x) * mix(1.14, 1.0, clamp(_e40, 0.0, 1.0)));
float _e50 = _group_0_binding_0.eye.y;
float _e56 = _group_0_binding_0.fx.x;
h = max(((_e50 * look.y) * _e56), 0.02);
float _e61 = h;
float _e62 = w;
if ((_e61 < _e62)) {
vec2 _e64 = e;
e = _e64.yx;
float t_2 = w;
float _e67 = h;
w = _e67;
h = t_2;
}
float _e70 = e.y;
float _e71 = w;
float _e72 = h;
float _e74 = h;
float _e75 = w;
float _e78 = e.y;
e.y = (_e78 - clamp(_e70, (_e71 - _e72), (_e74 - _e75)));
vec2 _e80 = e;
float _e82 = w;
return (length(_e80) - _e82);
}
float eyes(vec3 n_1) {
float _e4 = _group_0_binding_0.eye.x;
if ((_e4 < 0.004)) {
return 9.0;
}
vec4 _e11 = _group_0_binding_0.look;
float _e16 = _group_0_binding_0.brow.x;
float _e17 = eye(n_1, -1.0, _e11.xy, _e16);
vec4 _e21 = _group_0_binding_0.look;
float _e26 = _group_0_binding_0.brow.y;
float _e27 = eye(n_1, 1.0, _e21.zw, _e26);
return min(_e17, _e27);
}
float inked(float e_1) {
return (1.0 - smoothstep(-0.006, 0.01, e_1));
}
vec4 shade(Hit h_1) {
vec3 col = vec3(0.0);
float a_4 = 0.0;
float time_1 = _group_0_binding_0.time;
float _e7 = _group_0_binding_0.gear.x;
float round_ = (1.0 - _e7);
mat3x3 _e11 = spinHead;
vec3 b_9 = (_e11 * h_1.b);
float facing = clamp(dot(-(h_1.dir), h_1.n), 0.0, 1.0);
float away = (1.0 - facing);
float lit = clamp(((dot(h_1.n, LIGHT) + 0.75) / 1.75), 0.0, 1.0);
float low_2 = (smoothstep(0.05, -0.95, b_9.y) * round_);
float hang_1 = smoothstep(0.22, -0.85, b_9.y);
float _e41 = front();
float _e44 = drape((atan(b_9.x, b_9.z) - _e41), b_9.y, hang_1);
float _e68 = noise(((h_1.q * 3.0) + vec3((time_1 * 0.2))));
vec3 _e79 = ramp(vec3(0.5, 0.64, 0.97), vec3(0.72, 0.84, 1.0), vec3(0.91, 0.955, 1.0), vec3(1.0), ((((lit * 0.98) + (0.06 * (_e68 - 0.5))) - (0.1 * low_2)) + 0.05));
col = _e79;
vec3 _e89 = col;
col = (_e89 * mix(vec3(0.8, 0.86, 1.0), vec3(1.0), h_1.ao));
vec3 _e91 = col;
col = mix(_e91, vec3(0.6, 0.74, 1.0), (pow(away, 2.2) * 0.75));
vec3 _e101 = col;
col = mix(_e101, vec3(0.62, 0.76, 1.0), (((smoothstep(0.15, -0.75, _e44) * hang_1) * 0.55) * round_));
vec3 _e114 = col;
col = mix(_e114, vec3(0.74, 0.84, 1.0), (low_2 * 0.25));
float shine = clamp(dot(reflect(h_1.dir, h_1.n), LIGHT), 0.0, 1.0);
vec3 _e132 = col;
col = (_e132 + vec3((0.1 * pow(shine, 14.0))));
vec3 _e137 = face(h_1.q, h_1.b);
float _e138 = eyes(_e137);
float _e139 = inked(_e138);
vec3 _e140 = col;
col = mix(_e140, (vec3(0.033, 0.0825, 0.275) + vec3((0.5 * pow(shine, 180.0)))), _e139);
float _e168 = noise(vec3((h_1.b.x * 3.0), ((h_1.b.y * 2.2) + (time_1 * 0.25)), (h_1.b.z * 3.0)));
float _e180 = noise(((h_1.b * 7.0) + vec3(0.0, (time_1 * 0.4), 0.0)));
float mist = ((_e168 * 0.6) + (_e180 * 0.4));
a_4 = (mix(0.98, (0.2 + (0.55 * mist)), smoothstep(0.3, 1.0, low_2)) + (((0.22 * away) * away) * low_2));
float _e208 = a_4;
a_4 = (_e208 * mix(1.0, smoothstep(0.0, 0.42, (facing + 0.18)), (0.55 * round_)));
vec3 _e210 = col;
float _e218 = _group_0_binding_0.fx.z;
col = mix(_e210, vec3(0.42, 0.64, 1.0), (((_e218 * low_2) * 0.85) * (1.0 - _e139)));
float _e226 = a_4;
float _e227 = a_4;
float _e228 = a_4;
float _e237 = _group_0_binding_0.fx.z;
a_4 = mix(_e226, max(_e227, (0.62 * step(0.02, _e228))), _e237);
vec3 _e239 = col;
float _e243 = a_4;
return vec4(min(_e239, vec3(1.0)), max(clamp(_e243, 0.0, 1.0), _e139));
}
float hash(vec3 v) {
vec3 p_5 = (fract(((v * 0.3183099) + vec3(0.1))) * 17.0);
return fract((((p_5.x * p_5.y) * p_5.z) * ((p_5.x + p_5.y) + p_5.z)));
}
vec3 noise3_(vec3 x_1, vec2 gap) {
float _e2 = noise(x_1);
float _e6 = noise((x_1 + vec3(gap.x)));
float _e10 = noise((x_1 + vec3(gap.y)));
return vec3(_e2, _e6, _e10);
}
float fbm(vec3 p) {
float _e1 = noise(p);
float _e9 = noise(((p * 2.03) + vec3(7.0)));
float _e18 = noise(((p * 4.1) + vec3(3.0)));
return (((_e1 * 0.55) + (_e9 * 0.28)) + (_e18 * 0.17));
}
float cogs(vec3 b_4) {
float a_5 = 0.0;
float l_2 = length(b_4.xy);
float _e9 = _group_0_binding_0.gear.y;
a_5 = ((atan(b_4.y, b_4.x) + _e9) + 0.5236);
float _e14 = a_5;
float _e15 = a_5;
a_5 = ((_e14 - (1.0472 * floor((_e15 / 1.0472)))) - 0.5236);
float _e24 = a_5;
float _e26 = a_5;
vec2 v_1 = (l_2 * vec2(cos(_e24), abs(sin(_e26))));
vec2 k_3 = vec2((abs((v_1.x - 0.8)) - 0.18), ((v_1.y - 0.215) + (0.16 * (v_1.x - 0.8))));
float t_3 = ((length(max(k_3, vec2(0.0))) + min(max(k_3.x, k_3.y), 0.0)) - 0.045);
float _e62 = smin((l_2 - 0.76), t_3, 0.07);
float z = (length(vec3(b_4.xy, (abs(b_4.z) + 0.38))) - 1.24);
float h_5 = (max((0.16 - abs((_e62 - z))), 0.0) / 0.16);
return (max(_e62, z) + ((h_5 * h_5) * 0.04));
}
vec3 toBody(vec3 at_1) {
vec3 p_1 = vec3(0.0);
p_1 = at_1;
float _e6 = _group_0_binding_0.body.z;
float _e9 = p_1.y;
p_1.y = (_e9 + (1.0 - _e6));
float _e14 = _group_0_binding_0.body.w;
mat2x2 _e16 = rot(-(_e14));
vec3 _e17 = p_1;
vec2 leaned = (_e16 * _e17.xy);
float _e24 = _group_0_binding_0.wob.x;
float _e34 = p_1.z;
p_1 = vec3((leaned.x - (((_e24 * leaned.y) * leaned.y) * 0.16)), leaned.y, _e34);
vec3 _e36 = p_1;
vec4 _e39 = _group_0_binding_0.body;
p_1 = (_e36 / _e39.xyx);
float _e44 = sink;
float _e47 = p_1.y;
p_1.y = (_e47 - (1.0 - _e44));
vec3 _e49 = p_1;
return _e49;
}
float window(vec3 r) {
float pane = ((smoothstep(0.56, 0.7, r.y) * smoothstep(0.97, 0.88, r.y)) * smoothstep(0.52, 0.36, abs((r.x + 0.34))));
float lamp = smoothstep(0.95, 0.98, dot(r, vec3(0.7644708, 0.20385888, 0.6115766)));
return (((pane * 0.85) + (0.4 * lamp)) + (0.14 * smoothstep(-0.2, 1.0, r.y)));
}
float cubed() {
float _e3 = _group_0_binding_0.form.x;
float _e8 = _group_0_binding_0.gear.x;
return (clamp(_e3, 0.0, 1.0) * (1.0 - _e8));
}
float peak(vec3 q_2) {
vec4 d_2 = vec4(0.0);
d_2 = max(vec4(((0.8 * abs(q_2.x)) + (0.45 * q_2.y)), ((0.8 * abs(q_2.z)) + (0.45 * q_2.y)), (-0.8 * q_2.y), (0.52 * q_2.y)), vec4(0.0001));
vec4 _e28 = d_2;
vec4 _e29 = d_2;
d_2 = (_e29 * _e28);
vec4 _e31 = d_2;
vec4 _e32 = d_2;
d_2 = (_e32 * _e31);
vec4 _e34 = d_2;
vec4 _e35 = d_2;
d_2 = (_e35 * _e34);
float _e38 = d_2.x;
float _e40 = d_2.y;
float _e43 = d_2.z;
float _e46 = d_2.w;
return (pow((((_e38 + _e40) + _e43) + _e46), 0.125) / ((0.565 * length(q_2)) + 0.0001));
}
float boxy(vec3 q_3) {
vec3 a_6 = vec3(0.0);
float form_1 = _group_0_binding_0.form.x;
if ((abs(form_1) < 0.001)) {
return 1.0;
}
if ((form_1 < 0.0)) {
float _e11 = peak(q_3);
float _e16 = _group_0_binding_0.gear.x;
return mix(1.0, _e11, (-(form_1) * (1.0 - _e16)));
}
a_6 = (abs(q_3) + vec3(0.0001));
float _e28 = a_6.x;
float _e30 = a_6.y;
float _e32 = a_6.z;
float m_2 = max(_e28, max(_e30, _e32));
vec3 _e35 = a_6;
a_6 = (_e35 / vec3(m_2));
vec3 _e38 = a_6;
vec3 _e39 = a_6;
vec3 _e41 = a_6;
a_6 = (_e41 * (_e38 * _e39));
vec3 _e43 = a_6;
vec3 _e44 = a_6;
a_6 = (_e44 * _e43);
float _e47 = a_6.x;
float _e49 = a_6.y;
float _e52 = a_6.z;
float l_3 = (m_2 * pow(((_e47 + _e49) + _e52), 0.16667));
float _e66 = _group_0_binding_0.gear.x;
return mix(1.0, (l_3 / ((0.865 * length(q_3)) + 0.0001)), (form_1 * (1.0 - _e66)));
}
void setup() {
float gear = _group_0_binding_0.gear.x;
float _e8 = _group_0_binding_0.form.x;
float _e17 = _group_0_binding_0.form.x;
sink = ((((_e8 > 0.0) ? 0.135 : -0.3) * _e17) * (1.0 - gear));
vec4 _e24 = _group_0_binding_0.head;
vec4 c_7 = cos(_e24);
vec4 _e28 = _group_0_binding_0.head;
vec4 s_1 = sin(_e28);
mat3x3 yaw = mat3x3(vec3(c_7.x, 0.0, s_1.x), vec3(0.0, 1.0, 0.0), vec3(-(s_1.x), 0.0, c_7.x));
mat3x3 pitch = mat3x3(vec3(1.0, 0.0, 0.0), vec3(0.0, c_7.y, -(s_1.y)), vec3(0.0, s_1.y, c_7.y));
mat3x3 roll = mat3x3(vec3(c_7.z, -(s_1.z), 0.0), vec3(s_1.z, c_7.z, 0.0), vec3(0.0, 0.0, 1.0));
toHead = ((roll * transpose(pitch)) * yaw);
float _e79 = _group_0_binding_0.head.w;
if ((_e79 != 0.0)) {
vec3 k_4 = vec3(-0.19081, 0.98163, 0.0);
float t_4 = (1.0 - c_7.w);
mat3x3 _e129 = toHead;
toHead = (_e129 * mat3x3(vec3((((t_4 * k_4.x) * k_4.x) + c_7.w), ((t_4 * k_4.x) * k_4.y), (s_1.w * k_4.y)), vec3(((t_4 * k_4.x) * k_4.y), (((t_4 * k_4.y) * k_4.y) + c_7.w), (-(s_1.w) * k_4.x)), vec3((-(s_1.w) * k_4.y), (s_1.w * k_4.x), c_7.w)));
}
float _e133 = _group_0_binding_0.roll;
float rc = cos(_e133);
float _e137 = _group_0_binding_0.roll;
float rs = sin(_e137);
spinHead = mat3x3(vec3(rc, rs, 0.0), vec3(-(rs), rc, 0.0), vec3(0.0, 0.0, 1.0));
mat3x3 _e152 = spinHead;
mat3x3 _e153 = toHead;
toHead = (_e153 * _e152);
float _e159 = _group_0_binding_0.body.x;
float _e163 = _group_0_binding_0.body.y;
float _e175 = _group_0_binding_0.form.x;
float _e184 = _group_0_binding_0.form.x;
scale = (((min(_e159, _e163) * 0.5) * (1.0 - (0.22 * gear))) * ((1.0 - (0.3 * clamp(_e175, 0.0, 1.0))) - (0.45 * clamp(-(_e184), 0.0, 1.0))));
return;
}
Ray camera() {
vec2 _e1 = coord;
vec2 _e6 = _group_0_binding_0.size;
float _e11 = _group_0_binding_0.size.y;
vec2 uv = (((_e1 * 2.0) - _e6) / vec2(_e11));
float _e18 = _group_0_binding_0.form.y;
float _e22 = _group_0_binding_0.size.y;
pixel = (16.83 / (_e18 * _e22));
vec3 origin = vec3(0.0, 0.5, 8.5);
vec3 f_3 = normalize((vec3(0.0, -0.02, 0.0) - origin));
vec3 r_2 = normalize(cross(f_3, vec3(0.0, 1.0, 0.0)));
float _e45 = _group_0_binding_0.form.y;
return Ray(origin, normalize((((f_3 * _e45) + (uv.x * r_2)) + (uv.y * cross(r_2, f_3)))));
}
float leave(Ray ray) {
float h_6 = _group_0_binding_0.body.y;
float _e8 = _group_0_binding_0.wob.x;
float b_10 = (((0.16 * _e8) * h_6) * h_6);
float _e16 = _group_0_binding_0.body.w;
mat2x2 _e17 = rot(_e16);
float _e19 = sink;
vec2 c_8 = (_e17 * vec2(b_10, (h_6 * (1.0 - _e19))));
float _e32 = _group_0_binding_0.body.z;
vec3 k_5 = (vec3(c_8.x, ((c_8.y - 1.0) + _e32), 0.0) - ray.origin);
float _e40 = _group_0_binding_0.reach;
float _e44 = _group_0_binding_0.body.x;
float _e52 = pixel;
float r_3 = (((_e40 * max(_e44, h_6)) + (4.0 * abs(b_10))) + (_e52 * 4.0));
float m_3 = dot(k_5, ray.dir);
float d_3 = (((r_3 * r_3) - dot(k_5, k_5)) + (m_3 * m_3));
return ((d_3 < 0.0) ? -1.0 : (m_3 + sqrt(max(d_3, 0.0))));
}
float ground(Ray ray_1) {
float t_5 = ((-1.02 - ray_1.origin.y) / ray_1.dir.y);
if ((t_5 < 0.0)) {
return 0.0;
}
vec3 g_2 = (ray_1.origin + (ray_1.dir * t_5));
float _e18 = _group_0_binding_0.body.z;
float h_7 = max(_e18, 0.0);
float _e25 = _group_0_binding_0.body.x;
vec2 e_2 = (g_2.xz / vec2((_e25 * (0.95 + (h_7 * 0.3))), (0.8 + (h_7 * 0.3))));
return ((exp((-(dot(e_2, e_2)) * 2.4)) * 0.3) / (1.0 + (h_7 * 2.2)));
}
float form(vec3 q_4, vec3 b_5) {
float _e2 = boxy(q_4);
float _e5 = shape((q_4 * _e2), (b_5 * _e2));
float _e9 = _group_0_binding_0.gear.x;
if ((_e9 <= 0.001)) {
return _e5;
}
float _e12 = cogs(b_5);
float _e23 = grow(b_5);
return mix(_e5, (_e12 + (clamp(((_e5 - length(b_5)) + 1.0), -0.13, 0.26) * 0.0)), _e23);
}
float map(vec3 p_2) {
vec3 _e1 = toBody(p_2);
mat3x3 _e3 = toHead;
float _e5 = form((_e3 * _e1), _e1);
float _e7 = scale;
return (_e5 * _e7);
}
vec3 normal(vec3 p_3) {
vec2 e_3 = vec2(0.004, -0.004);
float _e7 = map((p_3 + e_3.xyy));
float _e12 = map((p_3 + e_3.yyx));
float _e18 = map((p_3 + e_3.yxy));
float _e24 = map((p_3 + e_3.xxx));
return normalize(((((e_3.xyy * _e7) + (e_3.yyx * _e12)) + (e_3.yxy * _e18)) + (e_3.xxx * _e24)));
}
Hit surface(vec3 p_4, vec3 dir) {
vec3 _e2 = normal(p_4);
vec3 _e3 = toBody(p_4);
mat3x3 _e5 = toHead;
vec3 q_5 = (_e5 * _e3);
float _e7 = boxy(q_5);
float _e11 = map((p_4 + (_e2 * 0.16)));
float _e13 = scale;
float _e22 = map((p_4 + (_e2 * 0.4)));
float _e24 = scale;
float ao = clamp((((_e11 / (0.16 * _e13)) * 0.6) + ((_e22 / (0.4 * _e24)) * 0.4)), 0.0, 1.0);
mat3x3 _e35 = toHead;
return Hit(p_4, (q_5 * _e7), (_e3 * _e7), _e2, (_e35 * _e2), dir, ao);
}
Trace trace(Ray ray_2) {
float t = 6.6;
float nearest = 1000.0;
float at_2 = 0.0;
int i = 0;
float _e1 = leave(ray_2);
float end = min(_e1, 10.8);
float _e8 = t;
at_2 = _e8;
bool loop_init = true;
while(true) {
if (!loop_init) {
int _e35 = i;
i = (_e35 + 1);
}
loop_init = false;
int _e12 = i;
float _e15 = t;
if (((_e12 < 72) && (_e15 <= end))) {
} else {
break;
}
{
float _e20 = t;
float _e23 = map((ray_2.origin + (ray_2.dir * _e20)));
float _e24 = nearest;
if ((_e23 < _e24)) {
nearest = _e23;
float _e26 = t;
at_2 = _e26;
}
if ((_e23 < 0.0016)) {
float _e29 = t;
return Trace(_e29, 1.0);
}
float _e32 = t;
t = (_e32 + _e23);
}
}
float _e37 = at_2;
float _e39 = pixel;
float _e42 = nearest;
return Trace(_e37, (1.0 - smoothstep(0.0, (_e39 * 1.3), _e42)));
}
vec4 moonlit(vec4 c_1, Hit h_2) {
float lum = dot(c_1.xyz, vec3(0.3, 0.59, 0.11));
float rim_1 = ((pow((1.0 - clamp(dot(h_2.n, -(h_2.dir)), 0.0, 1.0)), 2.4) * smoothstep(0.8, 0.25, lum)) * smoothstep(0.0, 0.15, (c_1.z - c_1.x)));
return vec4(mix(c_1.xyz, vec3(0.6, 0.79, 1.0), ((rim_1 * 0.85) * c_1.w)), c_1.w);
}
vec4 paint() {
vec4 c_2 = vec4(0.0);
Ray _e0 = camera();
float _e1 = ground(_e0);
float shadow = (_e1 * 1.0);
vec4 floor_ = vec4((vec3(0.05, 0.1, 0.3) * shadow), shadow);
Trace _e10 = trace(_e0);
if ((_e10.cover <= 0.0)) {
return floor_;
}
Hit _e20 = surface((_e0.origin + (_e0.dir * _e10.at)), _e0.dir);
vec4 _e21 = shade(_e20);
c_2 = _e21;
float _e27 = _group_0_binding_0.fx.z;
if ((MOONLIT && (_e27 > 0.5))) {
vec4 _e31 = c_2;
vec4 _e32 = moonlit(_e31, _e20);
c_2 = _e32;
}
float _e34 = c_2.w;
float a_10 = (_e34 * _e10.cover);
vec4 _e37 = c_2;
return (vec4((_e37.xyz * a_10), a_10) + (floor_ * (1.0 - a_10)));
}
vec3 gamut(float l, vec2 ab) {
vec3 g = vec3(0.0);
g = vec3(((l + (0.3963 * ab.x)) + (0.2158 * ab.y)), ((l - (0.1056 * ab.x)) - (0.0639 * ab.y)), ((l - (0.0895 * ab.x)) - (1.2915 * ab.y)));
vec3 _e28 = g;
vec3 _e29 = g;
vec3 _e31 = g;
g = ((_e28 * _e29) * _e31);
vec3 _e33 = g;
vec3 _e39 = g;
vec3 _e45 = g;
return vec3(dot(_e33, vec3(4.0767, -3.3077, 0.231)), dot(_e39, vec3(-1.2684, 2.6098, -0.3413)), dot(_e45, vec3(-0.0042, -0.7034, 1.7076)));
}
bool fits(vec3 u) {
return ((min(u.x, min(u.y, u.z)) > -0.004) && (max(u.x, max(u.y, u.z)) < 1.004));
}
vec3 tinted(vec3 c_3) {
float l_1 = 0.0;
vec3 u_1 = vec3(0.0);
float lo = 0.0;
float hi = 1.0;
int i_1 = 0;
vec3 k_6 = pow(clamp(c_3, vec3(0.0), vec3(1.0)), vec3(2.2));
vec3 m_4 = pow(vec3(dot(k_6, vec3(0.4122, 0.5363, 0.0515)), dot(k_6, vec3(0.2119, 0.6807, 0.1074)), dot(k_6, vec3(0.0883, 0.2817, 0.63))), vec3(0.33333334));
l_1 = dot(m_4, vec3(0.2105, 0.7936, -0.0041));
vec2 ab_1 = vec2(dot(m_4, vec3(1.978, -2.4286, 0.4506)), dot(m_4, vec3(0.0259, 0.7828, -0.8087)));
float w_2 = smoothstep(0.015, -0.03, ab_1.y);
float _e48 = _group_0_binding_0.tint.x;
float _e52 = _group_0_binding_0.tint.w;
float _e53 = l_1;
mat2x2 _e60 = rot((_e48 - (_e52 * max(0.0, (0.62 - _e53)))));
float _e66 = _group_0_binding_0.tint.y;
vec2 turned = ((transpose(_e60) * ab_1) * _e66);
float _e68 = l_1;
float _e69 = l_1;
float _e75 = _group_0_binding_0.tint.z;
float _e77 = l_1;
l_1 = mix(_e68, pow(max(_e69, 0.001), _e75), smoothstep(0.15, 0.5, _e77));
float _e82 = l_1;
vec3 _e83 = gamut(_e82, turned);
u_1 = _e83;
vec3 _e85 = u_1;
bool _e86 = fits(_e85);
if (!(_e86)) {
bool loop_init_1 = true;
while(true) {
if (!loop_init_1) {
int _e107 = i_1;
i_1 = (_e107 + 1);
}
loop_init_1 = false;
int _e94 = i_1;
if ((_e94 < 9)) {
} else {
break;
}
{
float _e97 = lo;
float _e98 = hi;
float mid = ((_e97 + _e98) * 0.5);
float _e102 = l_1;
vec3 _e104 = gamut(_e102, (turned * mid));
bool _e105 = fits(_e104);
if (_e105) {
lo = mid;
} else {
hi = mid;
}
}
}
float _e109 = l_1;
float _e110 = lo;
vec3 _e112 = gamut(_e109, (turned * _e110));
u_1 = _e112;
}
vec3 _e113 = u_1;
return mix(c_3, pow(clamp(_e113, vec3(0.0), vec3(1.0)), vec3(0.45454547)), w_2);
}
vec4 painted(vec4 position_1) {
vec2 _e4 = _group_0_binding_0.origin;
vec2 at_3 = (position_1.xy - _e4);
float _e11 = _group_0_binding_0.size.y;
coord = vec2(at_3.x, (_e11 - at_3.y));
setup();
vec4 _e15 = paint();
float _e19 = _group_0_binding_0.tint.x;
float _e25 = _group_0_binding_0.tint.y;
if ((((_e19 == 0.0) && (_e25 == 1.0)) || (_e15.w <= 0.002))) {
return _e15;
}
vec3 _e37 = tinted((_e15.xyz / vec3(_e15.w)));
return vec4((_e37 * _e15.w), _e15.w);
}
void main() {
vec4 position = gl_FragCoord;
vec4 _e1 = painted(position);
_fs2p_location0 = _e1;
return;
}`}});var Kn={};H(Kn,{default:()=>bt});var bt,$n=T(()=>{bt={vertex:`#version 300 es
precision highp float;
precision highp int;
struct Hair {
float whirl;
float thick;
};
struct Strand {
vec3 at;
vec3 tuft;
vec4 traits;
};
struct Tip {
vec3 p;
vec3 n;
};
struct Blade {
vec4 position;
vec3 color;
float side;
};
struct Orb {
vec4 head;
vec4 body;
vec4 fx;
vec4 eye;
vec4 look;
vec4 tint;
vec3 wob;
float reach;
vec3 motion;
float roll;
vec2 gear;
vec2 brow;
vec2 form;
vec2 size;
vec4 pupils;
vec3 cloth;
float time;
float seed;
float slack;
vec2 origin;
};
struct Ray {
vec3 origin;
vec3 dir;
};
struct Hit {
vec3 p;
vec3 q;
vec3 b;
vec3 n;
vec3 nq;
vec3 dir;
float ao;
};
const vec3 LIGHT = vec3(-0.42333376, 0.7196674, 0.55033386);
const vec3 NAVY = vec3(0.03, 0.075, 0.25);
layout(std140) uniform HairBlock { Hair _group_0_binding_1; };
layout(std140) uniform OrbBlock { Orb _group_0_binding_0; };
mat3x3 toHead = mat3x3(0.0);
float sink = 0.0;
mat3x3 spinHead = mat3x3(0.0);
float scale = 0.0;
layout(location = 0) in vec3 _p2vs_location0;
layout(location = 1) in vec3 _p2vs_location1;
layout(location = 2) in vec4 _p2vs_location2;
smooth out vec3 _vs2fs_location0;
smooth out float _vs2fs_location1;
float hash(vec3 v) {
vec3 p_4 = (fract(((v * 0.3183099) + vec3(0.1))) * 17.0);
return fract((((p_4.x * p_4.y) * p_4.z) * ((p_4.x + p_4.y) + p_4.z)));
}
vec3 hash3_(vec3 p_1) {
float _e1 = hash(p_1);
float _e5 = hash((p_1 + vec3(31.7)));
float _e9 = hash((p_1 + vec3(77.3)));
return vec3(_e1, _e5, _e9);
}
float smin(float a, float b, float k) {
float h_1 = (max((k - abs((a - b))), 0.0) / k);
return (min(a, b) - (((h_1 * h_1) * k) * 0.25));
}
float cogs(vec3 b_1) {
float a_1 = 0.0;
float l_2 = length(b_1.xy);
float _e9 = _group_0_binding_0.gear.y;
a_1 = ((atan(b_1.y, b_1.x) + _e9) + 0.5236);
float _e14 = a_1;
float _e15 = a_1;
a_1 = ((_e14 - (1.0472 * floor((_e15 / 1.0472)))) - 0.5236);
float _e24 = a_1;
float _e26 = a_1;
vec2 v_1 = (l_2 * vec2(cos(_e24), abs(sin(_e26))));
vec2 k_2 = vec2((abs((v_1.x - 0.8)) - 0.18), ((v_1.y - 0.215) + (0.16 * (v_1.x - 0.8))));
float t_1 = ((length(max(k_2, vec2(0.0))) + min(max(k_2.x, k_2.y), 0.0)) - 0.045);
float _e62 = smin((l_2 - 0.76), t_1, 0.07);
float z = (length(vec3(b_1.xy, (abs(b_1.z) + 0.38))) - 1.24);
float h_2 = (max((0.16 - abs((_e62 - z))), 0.0) / 0.16);
return (max(_e62, z) + ((h_2 * h_2) * 0.04));
}
vec3 cogNormal(vec3 g) {
vec2 e_2 = vec2(0.01, -0.01);
float _e7 = cogs((g + e_2.xyy));
float _e12 = cogs((g + e_2.yyx));
float _e18 = cogs((g + e_2.yxy));
float _e24 = cogs((g + e_2.xxx));
return normalize(((((e_2.xyy * _e7) + (e_2.yyx * _e12)) + (e_2.yxy * _e18)) + (e_2.xxx * _e24)));
}
mat2x2 rot(float a_2) {
float c_2 = cos(a_2);
float s_1 = sin(a_2);
return mat2x2(vec2(c_2, -(s_1)), vec2(s_1, c_2));
}
float eye(vec3 n, float side, vec2 look, float brow) {
vec2 e = vec2(0.0);
float w = 0.0;
float h = 0.0;
float _e7 = _group_0_binding_0.eye.z;
float a_6 = (side * _e7);
vec3 f_1 = normalize(vec3(sin(a_6), 0.05, cos(a_6)));
if ((dot(n, f_1) < 0.15)) {
return 9.0;
}
vec3 r_1 = normalize(cross(vec3(0.0, 1.0, 0.0), f_1));
mat2x2 _e24 = rot(brow);
e = (_e24 * vec2(dot(n, r_1), dot(n, cross(f_1, r_1))));
float _e34 = _group_0_binding_0.eye.x;
float _e40 = _group_0_binding_0.fx.x;
w = ((_e34 * look.x) * mix(1.14, 1.0, clamp(_e40, 0.0, 1.0)));
float _e50 = _group_0_binding_0.eye.y;
float _e56 = _group_0_binding_0.fx.x;
h = max(((_e50 * look.y) * _e56), 0.02);
float _e61 = h;
float _e62 = w;
if ((_e61 < _e62)) {
vec2 _e64 = e;
e = _e64.yx;
float t_2 = w;
float _e67 = h;
w = _e67;
h = t_2;
}
float _e70 = e.y;
float _e71 = w;
float _e72 = h;
float _e74 = h;
float _e75 = w;
float _e78 = e.y;
e.y = (_e78 - clamp(_e70, (_e71 - _e72), (_e74 - _e75)));
vec2 _e80 = e;
float _e82 = w;
return (length(_e80) - _e82);
}
float eyes(vec3 n_1) {
float _e4 = _group_0_binding_0.eye.x;
if ((_e4 < 0.004)) {
return 9.0;
}
vec4 _e11 = _group_0_binding_0.look;
float _e16 = _group_0_binding_0.brow.x;
float _e17 = eye(n_1, -1.0, _e11.xy, _e16);
vec4 _e21 = _group_0_binding_0.look;
float _e26 = _group_0_binding_0.brow.y;
float _e27 = eye(n_1, 1.0, _e21.zw, _e26);
return min(_e17, _e27);
}
float noise(vec3 x) {
vec3 f = vec3(0.0);
vec3 i_2 = floor(x);
f = fract(x);
vec3 _e4 = f;
vec3 _e5 = f;
vec3 _e7 = f;
f = ((_e4 * _e5) * (vec3(3.0) - (2.0 * _e7)));
vec3 a_7 = (fract(((i_2 * 0.3183099) + vec3(0.1))) * 17.0);
vec3 b_6 = (fract((((i_2 + vec3(1.0)) * 0.3183099) + vec3(0.1))) * 17.0);
vec4 X = vec4(a_7.x, b_6.x, a_7.x, b_6.x);
vec4 Y = vec4(a_7.y, a_7.y, b_6.y, b_6.y);
vec4 P = (X * Y);
vec4 S = (X + Y);
vec4 g_2 = fract(((P * a_7.z) * (S + vec4(a_7.z))));
vec4 h_3 = fract(((P * b_6.z) * (S + vec4(b_6.z))));
float _e66 = f.x;
vec4 m = mix(vec4(g_2.xz, h_3.xz), vec4(g_2.yw, h_3.yw), _e66);
float _e71 = f.y;
vec2 k_3 = mix(m.xz, m.yw, _e71);
float _e76 = f.z;
return mix(k_3.x, k_3.y, _e76);
}
vec3 noise3_(vec3 x_1, vec2 gap) {
float _e2 = noise(x_1);
float _e6 = noise((x_1 + vec3(gap.x)));
float _e10 = noise((x_1 + vec3(gap.y)));
return vec3(_e2, _e6, _e10);
}
float peak(vec3 q) {
vec4 d = vec4(0.0);
d = max(vec4(((0.8 * abs(q.x)) + (0.45 * q.y)), ((0.8 * abs(q.z)) + (0.45 * q.y)), (-0.8 * q.y), (0.52 * q.y)), vec4(0.0001));
vec4 _e28 = d;
vec4 _e29 = d;
d = (_e29 * _e28);
vec4 _e31 = d;
vec4 _e32 = d;
d = (_e32 * _e31);
vec4 _e34 = d;
vec4 _e35 = d;
d = (_e35 * _e34);
float _e38 = d.x;
float _e40 = d.y;
float _e43 = d.z;
float _e46 = d.w;
return (pow((((_e38 + _e40) + _e43) + _e46), 0.125) / ((0.565 * length(q)) + 0.0001));
}
float boxy(vec3 q_1) {
vec3 a_3 = vec3(0.0);
float form = _group_0_binding_0.form.x;
if ((abs(form) < 0.001)) {
return 1.0;
}
if ((form < 0.0)) {
float _e11 = peak(q_1);
float _e16 = _group_0_binding_0.gear.x;
return mix(1.0, _e11, (-(form) * (1.0 - _e16)));
}
a_3 = (abs(q_1) + vec3(0.0001));
float _e28 = a_3.x;
float _e30 = a_3.y;
float _e32 = a_3.z;
float m_1 = max(_e28, max(_e30, _e32));
vec3 _e35 = a_3;
a_3 = (_e35 / vec3(m_1));
vec3 _e38 = a_3;
vec3 _e39 = a_3;
vec3 _e41 = a_3;
a_3 = (_e41 * (_e38 * _e39));
vec3 _e43 = a_3;
vec3 _e44 = a_3;
a_3 = (_e44 * _e43);
float _e47 = a_3.x;
float _e49 = a_3.y;
float _e52 = a_3.z;
float l_3 = (m_1 * pow(((_e47 + _e49) + _e52), 0.16667));
float _e66 = _group_0_binding_0.gear.x;
return mix(1.0, (l_3 / ((0.865 * length(q_1)) + 0.0001)), (form * (1.0 - _e66)));
}
vec3 grown(Strand strand_1, float s) {
vec3 curl = vec3(0.0);
vec3 q_2 = vec3(0.0);
vec3 b_2 = vec3(0.0);
vec3 n_3 = strand_1.at;
vec4 traits = strand_1.traits;
float soft = _group_0_binding_0.eye.w;
float time = _group_0_binding_0.time;
float _e11 = eyes(n_3);
float clear = ((n_3.z > 0.0) ? smoothstep(0.0, 0.3, _e11) : 1.0);
float _e42 = _group_0_binding_0.motion.x;
float len = (((((0.28 + (0.12 * traits.x)) + (0.1 * (traits.w - 0.5))) * mix(1.0, 0.82, soft)) * mix(0.34, 1.0, clear)) * (1.0 + (0.62 * _e42)));
vec3 _e52 = hash3_(((n_3 * 37.0) + traits.xyz));
vec3 mess = (_e52 - vec3(0.5));
vec3 dir = normalize(((n_3 + (mess * mix(0.55, 0.28, soft))) + (((strand_1.tuft - n_3) * 1.7) * traits.w)));
vec3 _e77 = noise3_(((n_3 * 1.9) + vec3(2.0)), vec2(10.0, 20.0));
vec3 _e86 = hash3_((strand_1.tuft * 19.0));
curl = (((_e77 - vec3(0.5)) * 1.5) + ((_e86 - vec3(0.5)) * 0.75));
vec3 _e94 = curl;
vec3 _e97 = curl;
curl = (_e97 - (n_3 * dot(_e94, n_3)));
float phase = (traits.y * 6.28);
vec3 u_2 = normalize(cross(n_3, vec3(0.3, 0.9, 0.2)));
vec3 _e113 = curl;
q_2 = (((n_3 * 0.74) + ((dir * len) * s)) + ((((_e113 * len) * s) * s) * 0.62));
vec3 _e144 = q_2;
q_2 = (_e144 + ((((((u_2 * sin(((s * 5.5) + phase))) + (cross(n_3, u_2) * cos(((s * 4.7) + (phase * 1.7))))) * len) * 0.1) * s) * (1.0 - (0.5 * soft))));
float _e153 = _group_0_binding_1.whirl;
vec3 _e158 = q_2;
q_2 = (_e158 - ((((cross(vec3(0.0, 1.0, 0.0), n_3) * _e153) * len) * s) * s));
float _e163 = _group_0_binding_0.motion.x;
vec3 _e184 = q_2;
q_2 = (_e184 + (((0.03 * _e163) * s) * vec3(sin(((time * 46.0) + (traits.y * 6.0))), 0.0, cos(((time * 41.0) + (traits.x * 6.0))))));
vec3 _e210 = q_2;
q_2 = (_e210 + (((0.018 * s) * s) * vec3(sin((((time * 1.4) + (n_3.y * 4.0)) + (n_3.x * 2.0))), sin(((time * 1.1) + (n_3.z * 4.0))), 0.0)));
mat3x3 _e213 = toHead;
vec3 _e215 = q_2;
vec3 _e216 = q_2;
float _e217 = boxy(_e216);
b_2 = (transpose(_e213) * (_e215 / vec3(_e217)));
float _e224 = sink;
float _e230 = _group_0_binding_0.wob.y;
float _e237 = b_2.y;
b_2.y = (_e237 - (_e224 + (((len * s) * s) * (0.3 + (_e230 * 0.35)))));
float _e243 = _group_0_binding_0.wob.x;
float _e249 = b_2.x;
b_2.x = (_e249 - ((((_e243 * len) * s) * s) * 0.5));
vec3 _e251 = b_2;
return _e251;
}
Tip onGear(vec3 at, vec3 n_2) {
float t = 1.25;
int i = 0;
vec3 w_1 = vec3(0.0);
float gear = _group_0_binding_0.gear.x;
if ((gear <= 0.001)) {
return Tip(at, n_2);
}
bool loop_init = true;
while(true) {
if (!loop_init) {
int _e26 = i;
i = (_e26 + 1);
}
loop_init = false;
int _e13 = i;
if ((_e13 < 6)) {
} else {
break;
}
{
float _e16 = t;
float _e18 = cogs((n_2 * _e16));
float _e23 = t;
t = (_e23 - ((_e18 + 0.085) * 0.9));
}
}
float _e28 = t;
vec3 g_3 = (n_2 * _e28);
vec3 _e30 = cogNormal(g_3);
w_1 = (at - (n_2 * 0.74));
vec3 _e36 = w_1;
vec3 _e39 = w_1;
w_1 = (_e39 + ((_e30 - n_2) * dot(_e36, n_2)));
vec3 _e41 = w_1;
return Tip(mix(at, (g_3 + (_e41 * 0.3)), gear), normalize(mix(n_2, _e30, gear)));
}
vec3 toWorld(vec3 at_1) {
vec3 b_3 = vec3(0.0);
vec4 _e3 = _group_0_binding_0.body;
float _e9 = _group_0_binding_0.body.y;
b_3 = ((at_1 * _e3.xyx) + vec3(0.0, _e9, 0.0));
float _e19 = _group_0_binding_0.wob.x;
float _e21 = b_3.y;
float _e24 = b_3.y;
float _e28 = b_3.x;
b_3.x = (_e28 + (((_e19 * _e21) * _e24) * 0.16));
float _e33 = _group_0_binding_0.body.w;
mat2x2 _e35 = rot(-(_e33));
vec3 _e37 = b_3;
float _e41 = b_3.z;
b_3 = vec3((transpose(_e35) * _e37.xy), _e41);
float _e47 = _group_0_binding_0.body.z;
float _e50 = b_3.y;
b_3.y = (_e50 + (_e47 - 1.0));
float _e53 = b_3.y;
float below = (-0.97 - _e53);
if ((below <= 0.0)) {
vec3 _e58 = b_3;
return _e58;
}
float _e60 = b_3.x;
float _e72 = b_3.z;
vec3 _e74 = b_3;
return (vec3(_e60, (-0.97 - (0.05 * (1.0 - exp((-(below) * 9.0))))), _e72) + vec3(((normalize((_e74.xz + vec2(0.001))) * below) * 0.45), 0.0).xzy);
}
void setup() {
float gear_1 = _group_0_binding_0.gear.x;
float _e8 = _group_0_binding_0.form.x;
float _e17 = _group_0_binding_0.form.x;
sink = ((((_e8 > 0.0) ? 0.135 : -0.3) * _e17) * (1.0 - gear_1));
vec4 _e24 = _group_0_binding_0.head;
vec4 c_3 = cos(_e24);
vec4 _e28 = _group_0_binding_0.head;
vec4 s_2 = sin(_e28);
mat3x3 yaw = mat3x3(vec3(c_3.x, 0.0, s_2.x), vec3(0.0, 1.0, 0.0), vec3(-(s_2.x), 0.0, c_3.x));
mat3x3 pitch = mat3x3(vec3(1.0, 0.0, 0.0), vec3(0.0, c_3.y, -(s_2.y)), vec3(0.0, s_2.y, c_3.y));
mat3x3 roll = mat3x3(vec3(c_3.z, -(s_2.z), 0.0), vec3(s_2.z, c_3.z, 0.0), vec3(0.0, 0.0, 1.0));
toHead = ((roll * transpose(pitch)) * yaw);
float _e79 = _group_0_binding_0.head.w;
if ((_e79 != 0.0)) {
vec3 k_4 = vec3(-0.19081, 0.98163, 0.0);
float t_3 = (1.0 - c_3.w);
mat3x3 _e129 = toHead;
toHead = (_e129 * mat3x3(vec3((((t_3 * k_4.x) * k_4.x) + c_3.w), ((t_3 * k_4.x) * k_4.y), (s_2.w * k_4.y)), vec3(((t_3 * k_4.x) * k_4.y), (((t_3 * k_4.y) * k_4.y) + c_3.w), (-(s_2.w) * k_4.x)), vec3((-(s_2.w) * k_4.y), (s_2.w * k_4.x), c_3.w)));
}
float _e133 = _group_0_binding_0.roll;
float rc = cos(_e133);
float _e137 = _group_0_binding_0.roll;
float rs = sin(_e137);
spinHead = mat3x3(vec3(rc, rs, 0.0), vec3(-(rs), rc, 0.0), vec3(0.0, 0.0, 1.0));
mat3x3 _e152 = spinHead;
mat3x3 _e153 = toHead;
toHead = (_e153 * _e152);
float _e159 = _group_0_binding_0.body.x;
float _e163 = _group_0_binding_0.body.y;
float _e175 = _group_0_binding_0.form.x;
float _e184 = _group_0_binding_0.form.x;
scale = (((min(_e159, _e163) * 1.0) * (1.0 - (0.22 * gear_1))) * ((1.0 - (0.3 * clamp(_e175, 0.0, 1.0))) - (0.45 * clamp(-(_e184), 0.0, 1.0))));
return;
}
float cubed() {
float _e3 = _group_0_binding_0.form.x;
float _e8 = _group_0_binding_0.gear.x;
return (clamp(_e3, 0.0, 1.0) * (1.0 - _e8));
}
vec3 gamut(float l, vec2 ab) {
vec3 g_1 = vec3(0.0);
g_1 = vec3(((l + (0.3963 * ab.x)) + (0.2158 * ab.y)), ((l - (0.1056 * ab.x)) - (0.0639 * ab.y)), ((l - (0.0895 * ab.x)) - (1.2915 * ab.y)));
vec3 _e28 = g_1;
vec3 _e29 = g_1;
vec3 _e31 = g_1;
g_1 = ((_e28 * _e29) * _e31);
vec3 _e33 = g_1;
vec3 _e39 = g_1;
vec3 _e45 = g_1;
return vec3(dot(_e33, vec3(4.0767, -3.3077, 0.231)), dot(_e39, vec3(-1.2684, 2.6098, -0.3413)), dot(_e45, vec3(-0.0042, -0.7034, 1.7076)));
}
bool fits(vec3 u) {
return ((min(u.x, min(u.y, u.z)) > -0.004) && (max(u.x, max(u.y, u.z)) < 1.004));
}
vec3 tinted(vec3 c) {
float l_1 = 0.0;
vec3 u_1 = vec3(0.0);
float lo = 0.0;
float hi = 1.0;
int i_1 = 0;
vec3 k_5 = pow(clamp(c, vec3(0.0), vec3(1.0)), vec3(2.2));
vec3 m_2 = pow(vec3(dot(k_5, vec3(0.4122, 0.5363, 0.0515)), dot(k_5, vec3(0.2119, 0.6807, 0.1074)), dot(k_5, vec3(0.0883, 0.2817, 0.63))), vec3(0.33333334));
l_1 = dot(m_2, vec3(0.2105, 0.7936, -0.0041));
vec2 ab_1 = vec2(dot(m_2, vec3(1.978, -2.4286, 0.4506)), dot(m_2, vec3(0.0259, 0.7828, -0.8087)));
float w_2 = smoothstep(0.015, -0.03, ab_1.y);
float _e48 = _group_0_binding_0.tint.x;
float _e52 = _group_0_binding_0.tint.w;
float _e53 = l_1;
mat2x2 _e60 = rot((_e48 - (_e52 * max(0.0, (0.62 - _e53)))));
float _e66 = _group_0_binding_0.tint.y;
vec2 turned = ((transpose(_e60) * ab_1) * _e66);
float _e68 = l_1;
float _e69 = l_1;
float _e75 = _group_0_binding_0.tint.z;
float _e77 = l_1;
l_1 = mix(_e68, pow(max(_e69, 0.001), _e75), smoothstep(0.15, 0.5, _e77));
float _e82 = l_1;
vec3 _e83 = gamut(_e82, turned);
u_1 = _e83;
vec3 _e85 = u_1;
bool _e86 = fits(_e85);
if (!(_e86)) {
bool loop_init_1 = true;
while(true) {
if (!loop_init_1) {
int _e107 = i_1;
i_1 = (_e107 + 1);
}
loop_init_1 = false;
int _e94 = i_1;
if ((_e94 < 9)) {
} else {
break;
}
{
float _e97 = lo;
float _e98 = hi;
float mid = ((_e97 + _e98) * 0.5);
float _e102 = l_1;
vec3 _e104 = gamut(_e102, (turned * mid));
bool _e105 = fits(_e104);
if (_e105) {
lo = mid;
} else {
hi = mid;
}
}
}
float _e109 = l_1;
float _e110 = lo;
vec3 _e112 = gamut(_e109, (turned * _e110));
u_1 = _e112;
}
vec3 _e113 = u_1;
return mix(c, pow(clamp(_e113, vec3(0.0), vec3(1.0)), vec3(0.45454547)), w_2);
}
float fbm(vec3 p_2) {
float _e1 = noise(p_2);
float _e9 = noise(((p_2 * 2.03) + vec3(7.0)));
float _e18 = noise(((p_2 * 4.1) + vec3(3.0)));
return (((_e1 * 0.55) + (_e9 * 0.28)) + (_e18 * 0.17));
}
vec3 toBody(vec3 at_2) {
vec3 p_3 = vec3(0.0);
p_3 = at_2;
float _e6 = _group_0_binding_0.body.z;
float _e9 = p_3.y;
p_3.y = (_e9 + (1.0 - _e6));
float _e14 = _group_0_binding_0.body.w;
mat2x2 _e16 = rot(-(_e14));
vec3 _e17 = p_3;
vec2 leaned = (_e16 * _e17.xy);
float _e24 = _group_0_binding_0.wob.x;
float _e34 = p_3.z;
p_3 = vec3((leaned.x - (((_e24 * leaned.y) * leaned.y) * 0.16)), leaned.y, _e34);
vec3 _e36 = p_3;
vec4 _e39 = _group_0_binding_0.body;
p_3 = (_e36 / _e39.xyx);
float _e44 = sink;
float _e47 = p_3.y;
p_3.y = (_e47 - (1.0 - _e44));
vec3 _e49 = p_3;
return _e49;
}
float smax(float a_4, float b_4, float k_1) {
float _e5 = smin(-(a_4), -(b_4), k_1);
return -(_e5);
}
vec3 ramp(vec3 a_5, vec3 b_5, vec3 c_1, vec3 d_1, float at_3) {
float t_4 = (clamp(at_3, 0.0, 1.0) * 3.0);
if ((t_4 < 1.0)) {
return mix(a_5, b_5, t_4);
}
if ((t_4 < 2.0)) {
return mix(b_5, c_1, (t_4 - 1.0));
}
return mix(c_1, d_1, (t_4 - 2.0));
}
float window(vec3 r) {
float pane = ((smoothstep(0.56, 0.7, r.y) * smoothstep(0.97, 0.88, r.y)) * smoothstep(0.52, 0.36, abs((r.x + 0.34))));
float lamp = smoothstep(0.95, 0.98, dot(r, vec3(0.7644708, 0.20385888, 0.6115766)));
return (((pane * 0.85) + (0.4 * lamp)) + (0.14 * smoothstep(-0.2, 1.0, r.y)));
}
float inked(float e_1) {
return (1.0 - smoothstep(-0.006, 0.01, e_1));
}
float ground(Ray ray_1) {
float t_5 = ((-1.02 - ray_1.origin.y) / ray_1.dir.y);
if ((t_5 < 0.0)) {
return 0.0;
}
vec3 g_4 = (ray_1.origin + (ray_1.dir * t_5));
float _e18 = _group_0_binding_0.body.z;
float h_4 = max(_e18, 0.0);
float _e25 = _group_0_binding_0.body.x;
vec2 e_3 = (g_4.xz / vec2((_e25 * (0.95 + (h_4 * 0.3))), (0.8 + (h_4 * 0.3))));
return ((exp((-(dot(e_3, e_3)) * 2.4)) * 0.3) / (1.0 + (h_4 * 2.2)));
}
void main() {
uint corner = uint(gl_VertexID);
Strand strand = Strand(_p2vs_location0, _p2vs_location1, _p2vs_location2);
vec3 p = vec3(0.0);
vec3 col = vec3(0.0);
Blade out_ = Blade(vec4(0.0), vec3(0.0), 0.0);
setup();
vec4 traits_1 = strand.traits;
float soft_1 = _group_0_binding_0.eye.w;
float s_3 = (float((corner / 2u)) / 6.0);
float side_1 = ((float((corner & 1u)) * 2.0) - 1.0);
vec3 n_4 = strand.at;
vec3 squared = (pow(abs(n_4), vec3(5.0)) * sign(n_4));
mat3x3 _e27 = toHead;
float _e30 = cubed();
vec3 up = normalize((transpose(_e27) * normalize(mix(n_4, normalize(squared), (0.8 * _e30)))));
vec3 _e37 = grown(strand, s_3);
Tip _e38 = onGear(_e37, up);
vec3 _e40 = toWorld(_e38.p);
p = _e40;
vec3 _e44 = grown(strand, (s_3 + 0.04));
Tip _e45 = onGear(_e44, up);
vec3 _e47 = toWorld(_e45.p);
vec3 _e48 = p;
vec3 along = (_e47 - _e48);
vec3 origin = vec3(0.0, 0.5, 8.5);
vec3 f_2 = normalize((vec3(0.0, -0.02, 0.0) - origin));
vec3 r_2 = normalize(cross(f_2, vec3(0.0, 1.0, 0.0)));
vec3 _e66 = p;
vec3 to = normalize((_e66 - origin));
float _e74 = _group_0_binding_1.thick;
vec3 _e89 = p;
p = (_e89 + ((((normalize(cross(along, to)) * side_1) * _e74) * (0.75 + (0.5 * traits_1.z))) * pow(max((1.0 - s_3), 0.0), 0.55)));
vec3 _e91 = p;
vec3 e_4 = (_e91 - origin);
float z_1 = dot(e_4, f_2);
mat3x3 _e95 = toHead;
vec3 tuft = normalize((transpose(_e95) * strand.tuft));
vec3 dir_1 = normalize(along);
vec3 lean = normalize(((_e38.n + (((((_e38.n - tuft) * 2.2) * mix(1.0, 0.45, soft_1)) * traits_1.w) * s_3)) + ((0.3 * mix(1.0, 0.25, soft_1)) * dir_1)));
float light = clamp(((dot(lean, LIGHT) + 0.75) / 1.75), 0.0, 1.0);
float tone = mix(clamp(((s_3 * 0.9) + (0.16 * (traits_1.z - 0.5))), 0.0, 1.0), (0.34 + (0.42 * s_3)), (soft_1 * 0.85));
col = mix(vec3(0.31, 0.48, 0.87), vec3(0.53, 0.71, 0.98), clamp((tone * 2.0), 0.0, 1.0));
vec3 _e158 = col;
col = mix(_e158, vec3(0.87, 0.94, 1.0), clamp(((tone * 2.0) - 1.0), 0.0, 1.0));
vec3 _e178 = col;
col = (_e178 * mix(vec3(0.66, 0.73, 0.94), vec3(1.12, 1.1, 1.07), light));
float rim = (1.0 - abs(dot(_e38.n, to)));
vec3 _e192 = col;
col = (_e192 + (((vec3(0.11000001, 0.14400001, 0.19) * rim) * rim) * s_3));
float gloss = dot(dir_1, normalize((LIGHT - to)));
vec3 _e208 = col;
col = (_e208 + vec3(((0.07 * pow(max(0.0, (1.0 - (gloss * gloss))), 12.0)) * s_3)));
float _e220 = _group_0_binding_0.form.y;
out_.position = vec4(((vec2(dot(e_4, r_2), dot(e_4, cross(r_2, f_2))) * _e220) / vec2(z_1)), ((length(e_4) - 6.0) / 5.0), 1.0);
vec3 _e232 = col;
out_.color = _e232;
out_.side = side_1;
Blade _e234 = out_;
gl_Position = _e234.position;
_vs2fs_location0 = _e234.color;
_vs2fs_location1 = _e234.side;
gl_Position.yz = vec2(-gl_Position.y, gl_Position.z * 2.0 - gl_Position.w);
return;
}`,fragment:`#version 300 es
precision highp float;
precision highp int;
struct Hair {
float whirl;
float thick;
};
struct Strand {
vec3 at;
vec3 tuft;
vec4 traits;
};
struct Tip {
vec3 p;
vec3 n;
};
struct Blade {
vec4 position;
vec3 color;
float side;
};
struct Orb {
vec4 head;
vec4 body;
vec4 fx;
vec4 eye;
vec4 look;
vec4 tint;
vec3 wob;
float reach;
vec3 motion;
float roll;
vec2 gear;
vec2 brow;
vec2 form;
vec2 size;
vec4 pupils;
vec3 cloth;
float time;
float seed;
float slack;
vec2 origin;
};
struct Ray {
vec3 origin;
vec3 dir;
};
struct Hit {
vec3 p;
vec3 q;
vec3 b;
vec3 n;
vec3 nq;
vec3 dir;
float ao;
};
const vec3 LIGHT = vec3(-0.42333376, 0.7196674, 0.55033386);
const vec3 NAVY = vec3(0.03, 0.075, 0.25);
layout(std140) uniform OrbBlock { Orb _group_0_binding_0; };
smooth in vec3 _vs2fs_location0;
smooth in float _vs2fs_location1;
layout(location = 0) out vec4 _fs2p_location0;
float hash(vec3 v) {
vec3 p_4 = (fract(((v * 0.3183099) + vec3(0.1))) * 17.0);
return fract((((p_4.x * p_4.y) * p_4.z) * ((p_4.x + p_4.y) + p_4.z)));
}
vec3 hash3_(vec3 p_1) {
float _e1 = hash(p_1);
float _e5 = hash((p_1 + vec3(31.7)));
float _e9 = hash((p_1 + vec3(77.3)));
return vec3(_e1, _e5, _e9);
}
float smin(float a, float b, float k) {
float h_1 = (max((k - abs((a - b))), 0.0) / k);
return (min(a, b) - (((h_1 * h_1) * k) * 0.25));
}
float cogs(vec3 b_1) {
float a_1 = 0.0;
float l_2 = length(b_1.xy);
float _e9 = _group_0_binding_0.gear.y;
a_1 = ((atan(b_1.y, b_1.x) + _e9) + 0.5236);
float _e14 = a_1;
float _e15 = a_1;
a_1 = ((_e14 - (1.0472 * floor((_e15 / 1.0472)))) - 0.5236);
float _e24 = a_1;
float _e26 = a_1;
vec2 v_1 = (l_2 * vec2(cos(_e24), abs(sin(_e26))));
vec2 k_2 = vec2((abs((v_1.x - 0.8)) - 0.18), ((v_1.y - 0.215) + (0.16 * (v_1.x - 0.8))));
float t_1 = ((length(max(k_2, vec2(0.0))) + min(max(k_2.x, k_2.y), 0.0)) - 0.045);
float _e62 = smin((l_2 - 0.76), t_1, 0.07);
float z = (length(vec3(b_1.xy, (abs(b_1.z) + 0.38))) - 1.24);
float h_2 = (max((0.16 - abs((_e62 - z))), 0.0) / 0.16);
return (max(_e62, z) + ((h_2 * h_2) * 0.04));
}
vec3 cogNormal(vec3 g) {
vec2 e_2 = vec2(0.01, -0.01);
float _e7 = cogs((g + e_2.xyy));
float _e12 = cogs((g + e_2.yyx));
float _e18 = cogs((g + e_2.yxy));
float _e24 = cogs((g + e_2.xxx));
return normalize(((((e_2.xyy * _e7) + (e_2.yyx * _e12)) + (e_2.yxy * _e18)) + (e_2.xxx * _e24)));
}
mat2x2 rot(float a_2) {
float c_2 = cos(a_2);
float s_1 = sin(a_2);
return mat2x2(vec2(c_2, -(s_1)), vec2(s_1, c_2));
}
float eye(vec3 n, float side, vec2 look, float brow) {
vec2 e = vec2(0.0);
float w = 0.0;
float h = 0.0;
float _e7 = _group_0_binding_0.eye.z;
float a_6 = (side * _e7);
vec3 f_1 = normalize(vec3(sin(a_6), 0.05, cos(a_6)));
if ((dot(n, f_1) < 0.15)) {
return 9.0;
}
vec3 r_1 = normalize(cross(vec3(0.0, 1.0, 0.0), f_1));
mat2x2 _e24 = rot(brow);
e = (_e24 * vec2(dot(n, r_1), dot(n, cross(f_1, r_1))));
float _e34 = _group_0_binding_0.eye.x;
float _e40 = _group_0_binding_0.fx.x;
w = ((_e34 * look.x) * mix(1.14, 1.0, clamp(_e40, 0.0, 1.0)));
float _e50 = _group_0_binding_0.eye.y;
float _e56 = _group_0_binding_0.fx.x;
h = max(((_e50 * look.y) * _e56), 0.02);
float _e61 = h;
float _e62 = w;
if ((_e61 < _e62)) {
vec2 _e64 = e;
e = _e64.yx;
float t_2 = w;
float _e67 = h;
w = _e67;
h = t_2;
}
float _e70 = e.y;
float _e71 = w;
float _e72 = h;
float _e74 = h;
float _e75 = w;
float _e78 = e.y;
e.y = (_e78 - clamp(_e70, (_e71 - _e72), (_e74 - _e75)));
vec2 _e80 = e;
float _e82 = w;
return (length(_e80) - _e82);
}
float eyes(vec3 n_1) {
float _e4 = _group_0_binding_0.eye.x;
if ((_e4 < 0.004)) {
return 9.0;
}
vec4 _e11 = _group_0_binding_0.look;
float _e16 = _group_0_binding_0.brow.x;
float _e17 = eye(n_1, -1.0, _e11.xy, _e16);
vec4 _e21 = _group_0_binding_0.look;
float _e26 = _group_0_binding_0.brow.y;
float _e27 = eye(n_1, 1.0, _e21.zw, _e26);
return min(_e17, _e27);
}
float noise(vec3 x) {
vec3 f = vec3(0.0);
vec3 i_2 = floor(x);
f = fract(x);
vec3 _e4 = f;
vec3 _e5 = f;
vec3 _e7 = f;
f = ((_e4 * _e5) * (vec3(3.0) - (2.0 * _e7)));
vec3 a_7 = (fract(((i_2 * 0.3183099) + vec3(0.1))) * 17.0);
vec3 b_6 = (fract((((i_2 + vec3(1.0)) * 0.3183099) + vec3(0.1))) * 17.0);
vec4 X = vec4(a_7.x, b_6.x, a_7.x, b_6.x);
vec4 Y = vec4(a_7.y, a_7.y, b_6.y, b_6.y);
vec4 P = (X * Y);
vec4 S = (X + Y);
vec4 g_2 = fract(((P * a_7.z) * (S + vec4(a_7.z))));
vec4 h_3 = fract(((P * b_6.z) * (S + vec4(b_6.z))));
float _e66 = f.x;
vec4 m = mix(vec4(g_2.xz, h_3.xz), vec4(g_2.yw, h_3.yw), _e66);
float _e71 = f.y;
vec2 k_3 = mix(m.xz, m.yw, _e71);
float _e76 = f.z;
return mix(k_3.x, k_3.y, _e76);
}
vec3 noise3_(vec3 x_1, vec2 gap) {
float _e2 = noise(x_1);
float _e6 = noise((x_1 + vec3(gap.x)));
float _e10 = noise((x_1 + vec3(gap.y)));
return vec3(_e2, _e6, _e10);
}
float peak(vec3 q) {
vec4 d = vec4(0.0);
d = max(vec4(((0.8 * abs(q.x)) + (0.45 * q.y)), ((0.8 * abs(q.z)) + (0.45 * q.y)), (-0.8 * q.y), (0.52 * q.y)), vec4(0.0001));
vec4 _e28 = d;
vec4 _e29 = d;
d = (_e29 * _e28);
vec4 _e31 = d;
vec4 _e32 = d;
d = (_e32 * _e31);
vec4 _e34 = d;
vec4 _e35 = d;
d = (_e35 * _e34);
float _e38 = d.x;
float _e40 = d.y;
float _e43 = d.z;
float _e46 = d.w;
return (pow((((_e38 + _e40) + _e43) + _e46), 0.125) / ((0.565 * length(q)) + 0.0001));
}
float boxy(vec3 q_1) {
vec3 a_3 = vec3(0.0);
float form = _group_0_binding_0.form.x;
if ((abs(form) < 0.001)) {
return 1.0;
}
if ((form < 0.0)) {
float _e11 = peak(q_1);
float _e16 = _group_0_binding_0.gear.x;
return mix(1.0, _e11, (-(form) * (1.0 - _e16)));
}
a_3 = (abs(q_1) + vec3(0.0001));
float _e28 = a_3.x;
float _e30 = a_3.y;
float _e32 = a_3.z;
float m_1 = max(_e28, max(_e30, _e32));
vec3 _e35 = a_3;
a_3 = (_e35 / vec3(m_1));
vec3 _e38 = a_3;
vec3 _e39 = a_3;
vec3 _e41 = a_3;
a_3 = (_e41 * (_e38 * _e39));
vec3 _e43 = a_3;
vec3 _e44 = a_3;
a_3 = (_e44 * _e43);
float _e47 = a_3.x;
float _e49 = a_3.y;
float _e52 = a_3.z;
float l_3 = (m_1 * pow(((_e47 + _e49) + _e52), 0.16667));
float _e66 = _group_0_binding_0.gear.x;
return mix(1.0, (l_3 / ((0.865 * length(q_1)) + 0.0001)), (form * (1.0 - _e66)));
}
Tip onGear(vec3 at, vec3 n_2) {
float t = 1.25;
int i = 0;
vec3 w_1 = vec3(0.0);
float gear = _group_0_binding_0.gear.x;
if ((gear <= 0.001)) {
return Tip(at, n_2);
}
bool loop_init = true;
while(true) {
if (!loop_init) {
int _e26 = i;
i = (_e26 + 1);
}
loop_init = false;
int _e13 = i;
if ((_e13 < 6)) {
} else {
break;
}
{
float _e16 = t;
float _e18 = cogs((n_2 * _e16));
float _e23 = t;
t = (_e23 - ((_e18 + 0.085) * 0.9));
}
}
float _e28 = t;
vec3 g_3 = (n_2 * _e28);
vec3 _e30 = cogNormal(g_3);
w_1 = (at - (n_2 * 0.74));
vec3 _e36 = w_1;
vec3 _e39 = w_1;
w_1 = (_e39 + ((_e30 - n_2) * dot(_e36, n_2)));
vec3 _e41 = w_1;
return Tip(mix(at, (g_3 + (_e41 * 0.3)), gear), normalize(mix(n_2, _e30, gear)));
}
vec3 toWorld(vec3 at_1) {
vec3 b_3 = vec3(0.0);
vec4 _e3 = _group_0_binding_0.body;
float _e9 = _group_0_binding_0.body.y;
b_3 = ((at_1 * _e3.xyx) + vec3(0.0, _e9, 0.0));
float _e19 = _group_0_binding_0.wob.x;
float _e21 = b_3.y;
float _e24 = b_3.y;
float _e28 = b_3.x;
b_3.x = (_e28 + (((_e19 * _e21) * _e24) * 0.16));
float _e33 = _group_0_binding_0.body.w;
mat2x2 _e35 = rot(-(_e33));
vec3 _e37 = b_3;
float _e41 = b_3.z;
b_3 = vec3((transpose(_e35) * _e37.xy), _e41);
float _e47 = _group_0_binding_0.body.z;
float _e50 = b_3.y;
b_3.y = (_e50 + (_e47 - 1.0));
float _e53 = b_3.y;
float below = (-0.97 - _e53);
if ((below <= 0.0)) {
vec3 _e58 = b_3;
return _e58;
}
float _e60 = b_3.x;
float _e72 = b_3.z;
vec3 _e74 = b_3;
return (vec3(_e60, (-0.97 - (0.05 * (1.0 - exp((-(below) * 9.0))))), _e72) + vec3(((normalize((_e74.xz + vec2(0.001))) * below) * 0.45), 0.0).xzy);
}
float cubed() {
float _e3 = _group_0_binding_0.form.x;
float _e8 = _group_0_binding_0.gear.x;
return (clamp(_e3, 0.0, 1.0) * (1.0 - _e8));
}
vec3 gamut(float l, vec2 ab) {
vec3 g_1 = vec3(0.0);
g_1 = vec3(((l + (0.3963 * ab.x)) + (0.2158 * ab.y)), ((l - (0.1056 * ab.x)) - (0.0639 * ab.y)), ((l - (0.0895 * ab.x)) - (1.2915 * ab.y)));
vec3 _e28 = g_1;
vec3 _e29 = g_1;
vec3 _e31 = g_1;
g_1 = ((_e28 * _e29) * _e31);
vec3 _e33 = g_1;
vec3 _e39 = g_1;
vec3 _e45 = g_1;
return vec3(dot(_e33, vec3(4.0767, -3.3077, 0.231)), dot(_e39, vec3(-1.2684, 2.6098, -0.3413)), dot(_e45, vec3(-0.0042, -0.7034, 1.7076)));
}
bool fits(vec3 u) {
return ((min(u.x, min(u.y, u.z)) > -0.004) && (max(u.x, max(u.y, u.z)) < 1.004));
}
vec3 tinted(vec3 c) {
float l_1 = 0.0;
vec3 u_1 = vec3(0.0);
float lo = 0.0;
float hi = 1.0;
int i_1 = 0;
vec3 k_4 = pow(clamp(c, vec3(0.0), vec3(1.0)), vec3(2.2));
vec3 m_2 = pow(vec3(dot(k_4, vec3(0.4122, 0.5363, 0.0515)), dot(k_4, vec3(0.2119, 0.6807, 0.1074)), dot(k_4, vec3(0.0883, 0.2817, 0.63))), vec3(0.33333334));
l_1 = dot(m_2, vec3(0.2105, 0.7936, -0.0041));
vec2 ab_1 = vec2(dot(m_2, vec3(1.978, -2.4286, 0.4506)), dot(m_2, vec3(0.0259, 0.7828, -0.8087)));
float w_2 = smoothstep(0.015, -0.03, ab_1.y);
float _e48 = _group_0_binding_0.tint.x;
float _e52 = _group_0_binding_0.tint.w;
float _e53 = l_1;
mat2x2 _e60 = rot((_e48 - (_e52 * max(0.0, (0.62 - _e53)))));
float _e66 = _group_0_binding_0.tint.y;
vec2 turned = ((transpose(_e60) * ab_1) * _e66);
float _e68 = l_1;
float _e69 = l_1;
float _e75 = _group_0_binding_0.tint.z;
float _e77 = l_1;
l_1 = mix(_e68, pow(max(_e69, 0.001), _e75), smoothstep(0.15, 0.5, _e77));
float _e82 = l_1;
vec3 _e83 = gamut(_e82, turned);
u_1 = _e83;
vec3 _e85 = u_1;
bool _e86 = fits(_e85);
if (!(_e86)) {
bool loop_init_1 = true;
while(true) {
if (!loop_init_1) {
int _e107 = i_1;
i_1 = (_e107 + 1);
}
loop_init_1 = false;
int _e94 = i_1;
if ((_e94 < 9)) {
} else {
break;
}
{
float _e97 = lo;
float _e98 = hi;
float mid = ((_e97 + _e98) * 0.5);
float _e102 = l_1;
vec3 _e104 = gamut(_e102, (turned * mid));
bool _e105 = fits(_e104);
if (_e105) {
lo = mid;
} else {
hi = mid;
}
}
}
float _e109 = l_1;
float _e110 = lo;
vec3 _e112 = gamut(_e109, (turned * _e110));
u_1 = _e112;
}
vec3 _e113 = u_1;
return mix(c, pow(clamp(_e113, vec3(0.0), vec3(1.0)), vec3(0.45454547)), w_2);
}
float fbm(vec3 p_2) {
float _e1 = noise(p_2);
float _e9 = noise(((p_2 * 2.03) + vec3(7.0)));
float _e18 = noise(((p_2 * 4.1) + vec3(3.0)));
return (((_e1 * 0.55) + (_e9 * 0.28)) + (_e18 * 0.17));
}
float smax(float a_4, float b_4, float k_1) {
float _e5 = smin(-(a_4), -(b_4), k_1);
return -(_e5);
}
vec3 ramp(vec3 a_5, vec3 b_5, vec3 c_1, vec3 d_1, float at_3) {
float t_3 = (clamp(at_3, 0.0, 1.0) * 3.0);
if ((t_3 < 1.0)) {
return mix(a_5, b_5, t_3);
}
if ((t_3 < 2.0)) {
return mix(b_5, c_1, (t_3 - 1.0));
}
return mix(c_1, d_1, (t_3 - 2.0));
}
float window(vec3 r) {
float pane = ((smoothstep(0.56, 0.7, r.y) * smoothstep(0.97, 0.88, r.y)) * smoothstep(0.52, 0.36, abs((r.x + 0.34))));
float lamp = smoothstep(0.95, 0.98, dot(r, vec3(0.7644708, 0.20385888, 0.6115766)));
return (((pane * 0.85) + (0.4 * lamp)) + (0.14 * smoothstep(-0.2, 1.0, r.y)));
}
float inked(float e_1) {
return (1.0 - smoothstep(-0.006, 0.01, e_1));
}
float ground(Ray ray_1) {
float t_4 = ((-1.02 - ray_1.origin.y) / ray_1.dir.y);
if ((t_4 < 0.0)) {
return 0.0;
}
vec3 g_4 = (ray_1.origin + (ray_1.dir * t_4));
float _e18 = _group_0_binding_0.body.z;
float h_4 = max(_e18, 0.0);
float _e25 = _group_0_binding_0.body.x;
vec2 e_3 = (g_4.xz / vec2((_e25 * (0.95 + (h_4 * 0.3))), (0.8 + (h_4 * 0.3))));
return ((exp((-(dot(e_3, e_3)) * 2.4)) * 0.3) / (1.0 + (h_4 * 2.2)));
}
void main() {
Blade blade = Blade(gl_FragCoord, _vs2fs_location0, _vs2fs_location1);
vec3 col_1 = (blade.color * (1.0 - ((0.1 * blade.side) * blade.side)));
float _e13 = _group_0_binding_0.tint.x;
float _e19 = _group_0_binding_0.tint.y;
if (((_e13 == 0.0) && (_e19 == 1.0))) {
_fs2p_location0 = vec4(col_1, 1.0);
return;
}
vec3 _e25 = tinted(col_1);
_fs2p_location0 = vec4(_e25, 1.0);
return;
}`}});var jn={};H(jn,{default:()=>xt});var xt,Jn=T(()=>{xt={fragment:`#version 300 es
precision highp float;
precision highp int;
struct Orb {
vec4 head;
vec4 body;
vec4 fx;
vec4 eye;
vec4 look;
vec4 tint;
vec3 wob;
float reach;
vec3 motion;
float roll;
vec2 gear;
vec2 brow;
vec2 form;
vec2 size;
vec4 pupils;
vec3 cloth;
float time;
float seed;
float slack;
vec2 origin;
};
struct Hit {
vec3 p;
vec3 q;
vec3 b;
vec3 n;
vec3 nq;
vec3 dir;
float ao;
};
struct Ray {
vec3 origin;
vec3 dir;
};
struct Trace {
float at;
float cover;
};
const vec4 SHADOW = vec4(0.05, 0.1, 0.3, 1.0);
const bool MOONLIT = true;
const vec3 LIGHT = vec3(-0.42333376, 0.7196674, 0.55033386);
const vec3 NAVY = vec3(0.03, 0.075, 0.25);
layout(std140) uniform OrbBlock { Orb _group_0_binding_0; };
mat3x3 toHead = mat3x3(0.0);
float pixel = 0.0;
mat3x3 spinHead = mat3x3(0.0);
float scale = 0.0;
float sink = 0.0;
vec2 coord = vec2(0.0);
layout(location = 0) out vec4 _fs2p_location0;
float grow(vec3 b) {
float _e4 = _group_0_binding_0.gear.x;
return smoothstep(0.0, 1.0, ((_e4 * 2.1) - (0.55 + (0.5 * b.y))));
}
float shape(vec3 q, vec3 b_1) {
vec3 n_2 = normalize(q);
return (((length(q) - 1.0) - ((0.014 * sin(((n_2.x * 2.7) + 0.6))) * sin(((n_2.y * 3.1) + 2.1)))) - (0.01 * sin(((n_2.z * 4.3) + (n_2.x * 2.0)))));
}
float peak(vec3 q_1) {
vec4 d = vec4(0.0);
d = max(vec4(((0.8 * abs(q_1.x)) + (0.45 * q_1.y)), ((0.8 * abs(q_1.z)) + (0.45 * q_1.y)), (-0.8 * q_1.y), (0.52 * q_1.y)), vec4(0.0001));
vec4 _e28 = d;
vec4 _e29 = d;
d = (_e29 * _e28);
vec4 _e31 = d;
vec4 _e32 = d;
d = (_e32 * _e31);
vec4 _e34 = d;
vec4 _e35 = d;
d = (_e35 * _e34);
float _e38 = d.x;
float _e40 = d.y;
float _e43 = d.z;
float _e46 = d.w;
return (pow((((_e38 + _e40) + _e43) + _e46), 0.125) / ((0.565 * length(q_1)) + 0.0001));
}
float boxy(vec3 q_2) {
vec3 a = vec3(0.0);
float form_1 = _group_0_binding_0.form.x;
if ((abs(form_1) < 0.001)) {
return 1.0;
}
if ((form_1 < 0.0)) {
float _e11 = peak(q_2);
float _e16 = _group_0_binding_0.gear.x;
return mix(1.0, _e11, (-(form_1) * (1.0 - _e16)));
}
a = (abs(q_2) + vec3(0.0001));
float _e28 = a.x;
float _e30 = a.y;
float _e32 = a.z;
float m_1 = max(_e28, max(_e30, _e32));
vec3 _e35 = a;
a = (_e35 / vec3(m_1));
vec3 _e38 = a;
vec3 _e39 = a;
vec3 _e41 = a;
a = (_e41 * (_e38 * _e39));
vec3 _e43 = a;
vec3 _e44 = a;
a = (_e44 * _e43);
float _e47 = a.x;
float _e49 = a.y;
float _e52 = a.z;
float l_2 = (m_1 * pow(((_e47 + _e49) + _e52), 0.16667));
float _e66 = _group_0_binding_0.gear.x;
return mix(1.0, (l_2 / ((0.865 * length(q_2)) + 0.0001)), (form_1 * (1.0 - _e66)));
}
float smin(float a_1, float b_2, float k) {
float h_3 = (max((k - abs((a_1 - b_2))), 0.0) / k);
return (min(a_1, b_2) - (((h_3 * h_3) * k) * 0.25));
}
float cogs(vec3 b_3) {
float a_2 = 0.0;
float l_3 = length(b_3.xy);
float _e9 = _group_0_binding_0.gear.y;
a_2 = ((atan(b_3.y, b_3.x) + _e9) + 0.5236);
float _e14 = a_2;
float _e15 = a_2;
a_2 = ((_e14 - (1.0472 * floor((_e15 / 1.0472)))) - 0.5236);
float _e24 = a_2;
float _e26 = a_2;
vec2 v_2 = (l_3 * vec2(cos(_e24), abs(sin(_e26))));
vec2 k_2 = vec2((abs((v_2.x - 0.8)) - 0.18), ((v_2.y - 0.215) + (0.16 * (v_2.x - 0.8))));
float t_2 = ((length(max(k_2, vec2(0.0))) + min(max(k_2.x, k_2.y), 0.0)) - 0.045);
float _e62 = smin((l_3 - 0.76), t_2, 0.07);
float z = (length(vec3(b_3.xy, (abs(b_3.z) + 0.38))) - 1.24);
float h_4 = (max((0.16 - abs((_e62 - z))), 0.0) / 0.16);
return (max(_e62, z) + ((h_4 * h_4) * 0.04));
}
float form(vec3 q_3, vec3 b_4) {
float _e2 = boxy(q_3);
float _e5 = shape((q_3 * _e2), (b_4 * _e2));
float _e9 = _group_0_binding_0.gear.x;
if ((_e9 <= 0.001)) {
return _e5;
}
float _e12 = cogs(b_4);
float _e23 = grow(b_4);
return mix(_e5, (_e12 + (clamp(((_e5 - length(b_4)) + 1.0), -0.13, 0.26) * 0.12)), _e23);
}
float inside(vec3 x) {
mat3x3 _e2 = toHead;
float _e5 = form(x, (transpose(_e2) * x));
return _e5;
}
vec3 wall(vec3 x_1) {
vec2 e_2 = vec2(0.02, -0.02);
float _e7 = inside((x_1 + e_2.xyy));
float _e12 = inside((x_1 + e_2.yyx));
float _e18 = inside((x_1 + e_2.yxy));
float _e24 = inside((x_1 + e_2.xxx));
return normalize(((((e_2.xyy * _e7) + (e_2.yyx * _e12)) + (e_2.yxy * _e18)) + (e_2.xxx * _e24)));
}
vec3 room(vec3 v) {
vec3 c = vec3(0.0);
c = mix(vec3(0.16, 0.43, 0.84), vec3(0.8, 0.93, 1.0), smoothstep(-0.55, 0.45, (v.y + (0.25 * v.x))));
vec3 _e19 = c;
c = mix(_e19, vec3(1.0), smoothstep(0.35, 0.62, dot(v, vec3(-0.54632574, 0.8304151, 0.10926515))));
vec3 _e31 = c;
c = mix(_e31, vec3(0.1, 0.35, 0.78), (smoothstep(0.45, 0.8, dot(v, vec3(0.9192547, 0.10814761, -0.37851664))) * 0.55));
vec3 _e47 = c;
return mix(_e47, vec3(0.9, 0.975, 1.0), (smoothstep(0.6, 0.95, -(v.z)) * 0.35));
}
float noise(vec3 x_2) {
vec3 f = vec3(0.0);
vec3 i_3 = floor(x_2);
f = fract(x_2);
vec3 _e4 = f;
vec3 _e5 = f;
vec3 _e7 = f;
f = ((_e4 * _e5) * (vec3(3.0) - (2.0 * _e7)));
vec3 a_6 = (fract(((i_3 * 0.3183099) + vec3(0.1))) * 17.0);
vec3 b_7 = (fract((((i_3 + vec3(1.0)) * 0.3183099) + vec3(0.1))) * 17.0);
vec4 X = vec4(a_6.x, b_7.x, a_6.x, b_7.x);
vec4 Y = vec4(a_6.y, a_6.y, b_7.y, b_7.y);
vec4 P = (X * Y);
vec4 S = (X + Y);
vec4 g_1 = fract(((P * a_6.z) * (S + vec4(a_6.z))));
vec4 h_5 = fract(((P * b_7.z) * (S + vec4(b_7.z))));
float _e66 = f.x;
vec4 m_2 = mix(vec4(g_1.xz, h_5.xz), vec4(g_1.yw, h_5.yw), _e66);
float _e71 = f.y;
vec2 k_3 = mix(m_2.xz, m_2.yw, _e71);
float _e76 = f.z;
return mix(k_3.x, k_3.y, _e76);
}
float fbm(vec3 p) {
float _e1 = noise(p);
float _e9 = noise(((p * 2.03) + vec3(7.0)));
float _e18 = noise(((p * 4.1) + vec3(3.0)));
return (((_e1 * 0.55) + (_e9 * 0.28)) + (_e18 * 0.17));
}
vec3 seenThrough(vec3 q_4, vec3 m, vec3 dir, float height) {
float t = 0.05;
int i = 0;
vec3 col = vec3(0.0);
mat3x3 _e5 = toHead;
vec3 ray_3 = refract((_e5 * dir), m, 0.764);
bool loop_init = true;
while(true) {
if (!loop_init) {
int _e34 = i;
i = (_e34 + 1);
}
loop_init = false;
int _e13 = i;
float _e16 = t;
if (((_e13 < 26) && (_e16 <= 3.0))) {
} else {
break;
}
{
float _e20 = t;
float _e23 = inside((q_4 + (ray_3 * _e20)));
float d_2 = -(_e23);
if ((d_2 < 0.004)) {
break;
}
float _e31 = t;
t = (_e31 + max((d_2 * 0.9), 0.012));
}
}
float _e36 = t;
vec3 _e39 = wall((q_4 + (ray_3 * _e36)));
vec3 out_ = refract(ray_3, -(_e39), 1.3);
float trapped = smoothstep(0.12, 0.0, dot(out_, out_));
mat3x3 _e48 = toHead;
vec3 _e58 = room(normalize((transpose(_e48) * mix((out_ + (ray_3 * 0.001)), reflect(ray_3, -(_e39)), trapped))));
col = _e58;
float _e60 = t;
vec3 _e81 = col;
col = (_e81 * (exp((-(_e60) * vec3(0.24, 0.068, 0.01))) * mix(vec3(0.72, 0.86, 1.0), vec3(1.06, 1.03, 1.0), smoothstep(-1.0, 0.4, height))));
vec3 mid = (q_4 + (ray_3 * max(-(dot(q_4, ray_3)), 0.0)));
vec3 core = (mid - vec3(0.1, -0.12, 0.0));
float _e101 = _group_0_binding_0.seed;
float _e104 = fbm(((mid * vec3(2.2, 1.5, 2.2)) + vec3(_e101)));
float _e112 = noise(((mid * 6.0) + vec3(3.0)));
float cloudy = ((_e104 * 0.65) + (_e112 * 0.35));
vec3 _e116 = col;
return mix(_e116, vec3(0.93, 0.98, 1.0), (clamp((exp((-(dot(core, core)) * 2.4)) * smoothstep(0.22, 0.7, cloudy)), 0.0, 1.0) * 0.5));
}
mat2x2 rot(float a_3) {
float c_5 = cos(a_3);
float s = sin(a_3);
return mat2x2(vec2(c_5, -(s)), vec2(s, c_5));
}
float eye(vec3 n, float side, vec2 look, float brow) {
vec2 e = vec2(0.0);
float w = 0.0;
float h = 0.0;
float _e7 = _group_0_binding_0.eye.z;
float a_7 = (side * _e7);
vec3 f_1 = normalize(vec3(sin(a_7), 0.05, cos(a_7)));
if ((dot(n, f_1) < 0.15)) {
return 9.0;
}
vec3 r_1 = normalize(cross(vec3(0.0, 1.0, 0.0), f_1));
mat2x2 _e24 = rot(brow);
e = (_e24 * vec2(dot(n, r_1), dot(n, cross(f_1, r_1))));
float _e34 = _group_0_binding_0.eye.x;
float _e40 = _group_0_binding_0.fx.x;
w = ((_e34 * look.x) * mix(1.14, 1.0, clamp(_e40, 0.0, 1.0)));
float _e50 = _group_0_binding_0.eye.y;
float _e56 = _group_0_binding_0.fx.x;
h = max(((_e50 * look.y) * _e56), 0.02);
float _e61 = h;
float _e62 = w;
if ((_e61 < _e62)) {
vec2 _e64 = e;
e = _e64.yx;
float t_3 = w;
float _e67 = h;
w = _e67;
h = t_3;
}
float _e70 = e.y;
float _e71 = w;
float _e72 = h;
float _e74 = h;
float _e75 = w;
float _e78 = e.y;
e.y = (_e78 - clamp(_e70, (_e71 - _e72), (_e74 - _e75)));
vec2 _e80 = e;
float _e82 = w;
return (length(_e80) - _e82);
}
float eyes(vec3 n_1) {
float _e4 = _group_0_binding_0.eye.x;
if ((_e4 < 0.004)) {
return 9.0;
}
vec4 _e11 = _group_0_binding_0.look;
float _e16 = _group_0_binding_0.brow.x;
float _e17 = eye(n_1, -1.0, _e11.xy, _e16);
vec4 _e21 = _group_0_binding_0.look;
float _e26 = _group_0_binding_0.brow.y;
float _e27 = eye(n_1, 1.0, _e21.zw, _e26);
return min(_e17, _e27);
}
float cubed() {
float _e3 = _group_0_binding_0.form.x;
float _e8 = _group_0_binding_0.gear.x;
return (clamp(_e3, 0.0, 1.0) * (1.0 - _e8));
}
vec3 noise3_(vec3 x_3, vec2 gap) {
float _e2 = noise(x_3);
float _e6 = noise((x_3 + vec3(gap.x)));
float _e10 = noise((x_3 + vec3(gap.y)));
return vec3(_e2, _e6, _e10);
}
float hash(vec3 v_1) {
vec3 p_5 = (fract(((v_1 * 0.3183099) + vec3(0.1))) * 17.0);
return fract((((p_5.x * p_5.y) * p_5.z) * ((p_5.x + p_5.y) + p_5.z)));
}
float inked(float e_1) {
return (1.0 - smoothstep(-0.006, 0.01, e_1));
}
vec4 shade(Hit h_1) {
vec3 col_1 = vec3(0.0);
float _e3 = boxy(h_1.q);
vec3 q_5 = (h_1.q / vec3(_e3));
float _e7 = eyes(normalize(q_5));
float _e9 = pixel;
float fine = smoothstep(0.034, 0.012, _e9);
vec3 a_8 = abs(h_1.nq);
float _e25 = cubed();
float edge = ((1.0 - smoothstep(0.7, 0.97, max(a_8.x, max(a_8.y, a_8.z)))) * _e25);
vec3 _e32 = noise3_((q_5 * 2.3), vec2(11.0, 23.0));
vec3 _e46 = noise3_(((q_5 * 5.2) + vec3(4.0)), vec2(11.0, 23.0));
vec3 uneven = (((_e32 - vec3(0.5)) * 0.62) + ((_e46 - vec3(0.5)) * 0.26));
vec3 m_3 = normalize((h_1.nq + (uneven * mix(0.35, 1.0, smoothstep(0.0, 0.25, _e7)))));
mat3x3 _e64 = toHead;
vec3 n_3 = normalize((transpose(_e64) * m_3));
float away = (1.0 - clamp(dot(-(h_1.dir), n_3), 0.0, 1.0));
vec3 r_2 = reflect(h_1.dir, n_3);
float shine = clamp(dot(r_2, LIGHT), 0.0, 1.0);
vec3 _e82 = seenThrough(q_5, m_3, h_1.dir, h_1.b.y);
col_1 = _e82;
vec3 _e84 = col_1;
vec3 _e85 = room(r_2);
col_1 = mix(_e84, (_e85 * vec3(0.92, 0.97, 1.0)), ((0.03 + (0.97 * pow(away, 4.0))) * 0.8));
float _e105 = fbm(((q_5 * 2.6) + vec3(5.0)));
float _e113 = noise(((q_5 * 9.0) + vec3(2.0)));
float _e119 = noise((q_5 * 23.0));
float _e125 = noise((q_5 * 47.0));
float patches = ((((_e105 * 0.34) + (_e113 * 0.22)) + (_e119 * 0.24)) + ((_e125 * 0.2) * fine));
float _e148 = _group_0_binding_0.motion.x;
float cover = ((((patches + (0.2 * smoothstep(0.3, 1.0, h_1.b.y))) + (0.26 * edge)) + ((0.2 * away) * away)) + (0.34 * _e148));
float frost = (smoothstep(0.6, 0.92, cover) * smoothstep(0.0, 0.18, _e7));
vec3 _e164 = noise3_((q_5 * 24.0), vec2(7.0, 15.0));
vec3 grain = (_e164 - vec3(0.5));
mat3x3 _e169 = toHead;
vec3 rough = normalize((transpose(_e169) * normalize((h_1.nq + ((grain * 0.9) * fine)))));
vec3 _e179 = col_1;
col_1 = mix(_e179, mix(vec3(0.5, 0.73, 0.98), vec3(0.98, 0.995, 1.0), clamp(((dot(rough, LIGHT) * 0.75) + 0.36), 0.0, 1.0)), (frost * 0.8));
vec3 _e199 = col_1;
col_1 = mix(_e199, vec3(0.93, 0.98, 1.0), (smoothstep(0.25, 0.95, edge) * (0.1 + (0.42 * clamp(dot(n_3, LIGHT), 0.0, 1.0)))));
float lamp = dot(reflect(h_1.dir, normalize(mix(h_1.n, n_3, 0.55))), LIGHT);
vec3 _e239 = col_1;
col_1 = (_e239 + vec3((((0.75 * smoothstep(0.925, 0.975, lamp)) + (0.16 * pow(shine, 14.0))) * (1.0 - (0.6 * frost)))));
float _e245 = hash(floor((q_5 * 46.0)));
float _e253 = _group_0_binding_0.time;
vec3 _e267 = col_1;
col_1 = (_e267 + vec3(((((frost * fine) * smoothstep(0.975, 1.0, _e245)) * (0.5 + (0.5 * sin(((_e253 * 2.0) + (_e245 * 900.0)))))) * 0.5)));
vec3 _e270 = col_1;
float _e281 = inked(_e7);
return vec4(min(mix(_e270, (vec3(0.033, 0.0825, 0.275) + vec3((0.6 * pow(shine, 180.0)))), _e281), vec3(1.0)), 1.0);
}
vec3 toBody(vec3 at) {
vec3 p_1 = vec3(0.0);
p_1 = at;
float _e6 = _group_0_binding_0.body.z;
float _e9 = p_1.y;
p_1.y = (_e9 + (1.0 - _e6));
float _e14 = _group_0_binding_0.body.w;
mat2x2 _e16 = rot(-(_e14));
vec3 _e17 = p_1;
vec2 leaned = (_e16 * _e17.xy);
float _e24 = _group_0_binding_0.wob.x;
float _e34 = p_1.z;
p_1 = vec3((leaned.x - (((_e24 * leaned.y) * leaned.y) * 0.16)), leaned.y, _e34);
vec3 _e36 = p_1;
vec4 _e39 = _group_0_binding_0.body;
p_1 = (_e36 / _e39.xyx);
float _e44 = sink;
float _e47 = p_1.y;
p_1.y = (_e47 - (1.0 - _e44));
vec3 _e49 = p_1;
return _e49;
}
float smax(float a_4, float b_5, float k_1) {
float _e5 = smin(-(a_4), -(b_5), k_1);
return -(_e5);
}
vec3 ramp(vec3 a_5, vec3 b_6, vec3 c_1, vec3 d_1, float at_1) {
float t_4 = (clamp(at_1, 0.0, 1.0) * 3.0);
if ((t_4 < 1.0)) {
return mix(a_5, b_6, t_4);
}
if ((t_4 < 2.0)) {
return mix(b_6, c_1, (t_4 - 1.0));
}
return mix(c_1, d_1, (t_4 - 2.0));
}
float window(vec3 r) {
float pane = ((smoothstep(0.56, 0.7, r.y) * smoothstep(0.97, 0.88, r.y)) * smoothstep(0.52, 0.36, abs((r.x + 0.34))));
float lamp_1 = smoothstep(0.95, 0.98, dot(r, vec3(0.7644708, 0.20385888, 0.6115766)));
return (((pane * 0.85) + (0.4 * lamp_1)) + (0.14 * smoothstep(-0.2, 1.0, r.y)));
}
void setup() {
float gear = _group_0_binding_0.gear.x;
float _e8 = _group_0_binding_0.form.x;
float _e17 = _group_0_binding_0.form.x;
sink = ((((_e8 > 0.0) ? 0.135 : -0.3) * _e17) * (1.0 - gear));
vec4 _e24 = _group_0_binding_0.head;
vec4 c_6 = cos(_e24);
vec4 _e28 = _group_0_binding_0.head;
vec4 s_1 = sin(_e28);
mat3x3 yaw = mat3x3(vec3(c_6.x, 0.0, s_1.x), vec3(0.0, 1.0, 0.0), vec3(-(s_1.x), 0.0, c_6.x));
mat3x3 pitch = mat3x3(vec3(1.0, 0.0, 0.0), vec3(0.0, c_6.y, -(s_1.y)), vec3(0.0, s_1.y, c_6.y));
mat3x3 roll = mat3x3(vec3(c_6.z, -(s_1.z), 0.0), vec3(s_1.z, c_6.z, 0.0), vec3(0.0, 0.0, 1.0));
toHead = ((roll * transpose(pitch)) * yaw);
float _e79 = _group_0_binding_0.head.w;
if ((_e79 != 0.0)) {
vec3 k_4 = vec3(-0.19081, 0.98163, 0.0);
float t_5 = (1.0 - c_6.w);
mat3x3 _e129 = toHead;
toHead = (_e129 * mat3x3(vec3((((t_5 * k_4.x) * k_4.x) + c_6.w), ((t_5 * k_4.x) * k_4.y), (s_1.w * k_4.y)), vec3(((t_5 * k_4.x) * k_4.y), (((t_5 * k_4.y) * k_4.y) + c_6.w), (-(s_1.w) * k_4.x)), vec3((-(s_1.w) * k_4.y), (s_1.w * k_4.x), c_6.w)));
}
float _e133 = _group_0_binding_0.roll;
float rc = cos(_e133);
float _e137 = _group_0_binding_0.roll;
float rs = sin(_e137);
spinHead = mat3x3(vec3(rc, rs, 0.0), vec3(-(rs), rc, 0.0), vec3(0.0, 0.0, 1.0));
mat3x3 _e152 = spinHead;
mat3x3 _e153 = toHead;
toHead = (_e153 * _e152);
float _e159 = _group_0_binding_0.body.x;
float _e163 = _group_0_binding_0.body.y;
float _e175 = _group_0_binding_0.form.x;
float _e184 = _group_0_binding_0.form.x;
scale = (((min(_e159, _e163) * 0.8) * (1.0 - (0.22 * gear))) * ((1.0 - (0.3 * clamp(_e175, 0.0, 1.0))) - (0.45 * clamp(-(_e184), 0.0, 1.0))));
return;
}
Ray camera() {
vec2 _e1 = coord;
vec2 _e6 = _group_0_binding_0.size;
float _e11 = _group_0_binding_0.size.y;
vec2 uv = (((_e1 * 2.0) - _e6) / vec2(_e11));
float _e18 = _group_0_binding_0.form.y;
float _e22 = _group_0_binding_0.size.y;
pixel = (16.83 / (_e18 * _e22));
vec3 origin = vec3(0.0, 0.5, 8.5);
vec3 f_2 = normalize((vec3(0.0, -0.02, 0.0) - origin));
vec3 r_3 = normalize(cross(f_2, vec3(0.0, 1.0, 0.0)));
float _e45 = _group_0_binding_0.form.y;
return Ray(origin, normalize((((f_2 * _e45) + (uv.x * r_3)) + (uv.y * cross(r_3, f_2)))));
}
float leave(Ray ray) {
float h_6 = _group_0_binding_0.body.y;
float _e8 = _group_0_binding_0.wob.x;
float b_8 = (((0.16 * _e8) * h_6) * h_6);
float _e16 = _group_0_binding_0.body.w;
mat2x2 _e17 = rot(_e16);
float _e19 = sink;
vec2 c_7 = (_e17 * vec2(b_8, (h_6 * (1.0 - _e19))));
float _e32 = _group_0_binding_0.body.z;
vec3 k_5 = (vec3(c_7.x, ((c_7.y - 1.0) + _e32), 0.0) - ray.origin);
float _e40 = _group_0_binding_0.reach;
float _e44 = _group_0_binding_0.body.x;
float _e52 = pixel;
float r_4 = (((_e40 * max(_e44, h_6)) + (4.0 * abs(b_8))) + (_e52 * 4.0));
float m_4 = dot(k_5, ray.dir);
float d_3 = (((r_4 * r_4) - dot(k_5, k_5)) + (m_4 * m_4));
return ((d_3 < 0.0) ? -1.0 : (m_4 + sqrt(max(d_3, 0.0))));
}
float ground(Ray ray_1) {
float t_6 = ((-1.02 - ray_1.origin.y) / ray_1.dir.y);
if ((t_6 < 0.0)) {
return 0.0;
}
vec3 g_2 = (ray_1.origin + (ray_1.dir * t_6));
float _e18 = _group_0_binding_0.body.z;
float h_7 = max(_e18, 0.0);
float _e25 = _group_0_binding_0.body.x;
vec2 e_3 = (g_2.xz / vec2((_e25 * (0.95 + (h_7 * 0.3))), (0.8 + (h_7 * 0.3))));
return ((exp((-(dot(e_3, e_3)) * 2.4)) * 0.3) / (1.0 + (h_7 * 2.2)));
}
float map(vec3 p_2) {
vec3 _e1 = toBody(p_2);
mat3x3 _e3 = toHead;
float _e5 = form((_e3 * _e1), _e1);
float _e7 = scale;
return (_e5 * _e7);
}
vec3 normal(vec3 p_3) {
vec2 e_4 = vec2(0.004, -0.004);
float _e7 = map((p_3 + e_4.xyy));
float _e12 = map((p_3 + e_4.yyx));
float _e18 = map((p_3 + e_4.yxy));
float _e24 = map((p_3 + e_4.xxx));
return normalize(((((e_4.xyy * _e7) + (e_4.yyx * _e12)) + (e_4.yxy * _e18)) + (e_4.xxx * _e24)));
}
Hit surface(vec3 p_4, vec3 dir_1) {
vec3 _e2 = normal(p_4);
vec3 _e3 = toBody(p_4);
mat3x3 _e5 = toHead;
vec3 q_6 = (_e5 * _e3);
float _e7 = boxy(q_6);
float _e11 = map((p_4 + (_e2 * 0.16)));
float _e13 = scale;
float _e22 = map((p_4 + (_e2 * 0.4)));
float _e24 = scale;
float ao = clamp((((_e11 / (0.16 * _e13)) * 0.6) + ((_e22 / (0.4 * _e24)) * 0.4)), 0.0, 1.0);
mat3x3 _e35 = toHead;
return Hit(p_4, (q_6 * _e7), (_e3 * _e7), _e2, (_e35 * _e2), dir_1, ao);
}
Trace trace(Ray ray_2) {
float t_1 = 6.6;
float nearest = 1000.0;
float at_2 = 0.0;
int i_1 = 0;
float _e1 = leave(ray_2);
float end = min(_e1, 10.8);
float _e8 = t_1;
at_2 = _e8;
bool loop_init_1 = true;
while(true) {
if (!loop_init_1) {
int _e35 = i_1;
i_1 = (_e35 + 1);
}
loop_init_1 = false;
int _e12 = i_1;
float _e15 = t_1;
if (((_e12 < 72) && (_e15 <= end))) {
} else {
break;
}
{
float _e20 = t_1;
float _e23 = map((ray_2.origin + (ray_2.dir * _e20)));
float _e24 = nearest;
if ((_e23 < _e24)) {
nearest = _e23;
float _e26 = t_1;
at_2 = _e26;
}
if ((_e23 < 0.0016)) {
float _e29 = t_1;
return Trace(_e29, 1.0);
}
float _e32 = t_1;
t_1 = (_e32 + _e23);
}
}
float _e37 = at_2;
float _e39 = pixel;
float _e42 = nearest;
return Trace(_e37, (1.0 - smoothstep(0.0, (_e39 * 1.3), _e42)));
}
vec4 moonlit(vec4 c_2, Hit h_2) {
float lum = dot(c_2.xyz, vec3(0.3, 0.59, 0.11));
float rim = ((pow((1.0 - clamp(dot(h_2.n, -(h_2.dir)), 0.0, 1.0)), 2.4) * smoothstep(0.8, 0.25, lum)) * smoothstep(0.0, 0.15, (c_2.z - c_2.x)));
return vec4(mix(c_2.xyz, vec3(0.6, 0.79, 1.0), ((rim * 0.85) * c_2.w)), c_2.w);
}
vec4 paint() {
vec4 c_3 = vec4(0.0);
Ray _e0 = camera();
float _e1 = ground(_e0);
float shadow = (_e1 * 1.0);
vec4 floor_ = vec4((vec3(0.05, 0.1, 0.3) * shadow), shadow);
Trace _e10 = trace(_e0);
if ((_e10.cover <= 0.0)) {
return floor_;
}
Hit _e20 = surface((_e0.origin + (_e0.dir * _e10.at)), _e0.dir);
vec4 _e21 = shade(_e20);
c_3 = _e21;
float _e27 = _group_0_binding_0.fx.z;
if ((MOONLIT && (_e27 > 0.5))) {
vec4 _e31 = c_3;
vec4 _e32 = moonlit(_e31, _e20);
c_3 = _e32;
}
float _e34 = c_3.w;
float a_9 = (_e34 * _e10.cover);
vec4 _e37 = c_3;
return (vec4((_e37.xyz * a_9), a_9) + (floor_ * (1.0 - a_9)));
}
vec3 gamut(float l, vec2 ab) {
vec3 g = vec3(0.0);
g = vec3(((l + (0.3963 * ab.x)) + (0.2158 * ab.y)), ((l - (0.1056 * ab.x)) - (0.0639 * ab.y)), ((l - (0.0895 * ab.x)) - (1.2915 * ab.y)));
vec3 _e28 = g;
vec3 _e29 = g;
vec3 _e31 = g;
g = ((_e28 * _e29) * _e31);
vec3 _e33 = g;
vec3 _e39 = g;
vec3 _e45 = g;
return vec3(dot(_e33, vec3(4.0767, -3.3077, 0.231)), dot(_e39, vec3(-1.2684, 2.6098, -0.3413)), dot(_e45, vec3(-0.0042, -0.7034, 1.7076)));
}
bool fits(vec3 u) {
return ((min(u.x, min(u.y, u.z)) > -0.004) && (max(u.x, max(u.y, u.z)) < 1.004));
}
vec3 tinted(vec3 c_4) {
float l_1 = 0.0;
vec3 u_1 = vec3(0.0);
float lo = 0.0;
float hi = 1.0;
int i_2 = 0;
vec3 k_6 = pow(clamp(c_4, vec3(0.0), vec3(1.0)), vec3(2.2));
vec3 m_5 = pow(vec3(dot(k_6, vec3(0.4122, 0.5363, 0.0515)), dot(k_6, vec3(0.2119, 0.6807, 0.1074)), dot(k_6, vec3(0.0883, 0.2817, 0.63))), vec3(0.33333334));
l_1 = dot(m_5, vec3(0.2105, 0.7936, -0.0041));
vec2 ab_1 = vec2(dot(m_5, vec3(1.978, -2.4286, 0.4506)), dot(m_5, vec3(0.0259, 0.7828, -0.8087)));
float w_1 = smoothstep(0.015, -0.03, ab_1.y);
float _e48 = _group_0_binding_0.tint.x;
float _e52 = _group_0_binding_0.tint.w;
float _e53 = l_1;
mat2x2 _e60 = rot((_e48 - (_e52 * max(0.0, (0.62 - _e53)))));
float _e66 = _group_0_binding_0.tint.y;
vec2 turned = ((transpose(_e60) * ab_1) * _e66);
float _e68 = l_1;
float _e69 = l_1;
float _e75 = _group_0_binding_0.tint.z;
float _e77 = l_1;
l_1 = mix(_e68, pow(max(_e69, 0.001), _e75), smoothstep(0.15, 0.5, _e77));
float _e82 = l_1;
vec3 _e83 = gamut(_e82, turned);
u_1 = _e83;
vec3 _e85 = u_1;
bool _e86 = fits(_e85);
if (!(_e86)) {
bool loop_init_2 = true;
while(true) {
if (!loop_init_2) {
int _e107 = i_2;
i_2 = (_e107 + 1);
}
loop_init_2 = false;
int _e94 = i_2;
if ((_e94 < 9)) {
} else {
break;
}
{
float _e97 = lo;
float _e98 = hi;
float mid_1 = ((_e97 + _e98) * 0.5);
float _e102 = l_1;
vec3 _e104 = gamut(_e102, (turned * mid_1));
bool _e105 = fits(_e104);
if (_e105) {
lo = mid_1;
} else {
hi = mid_1;
}
}
}
float _e109 = l_1;
float _e110 = lo;
vec3 _e112 = gamut(_e109, (turned * _e110));
u_1 = _e112;
}
vec3 _e113 = u_1;
return mix(c_4, pow(clamp(_e113, vec3(0.0), vec3(1.0)), vec3(0.45454547)), w_1);
}
vec4 painted(vec4 position_1) {
vec2 _e4 = _group_0_binding_0.origin;
vec2 at_3 = (position_1.xy - _e4);
float _e11 = _group_0_binding_0.size.y;
coord = vec2(at_3.x, (_e11 - at_3.y));
setup();
vec4 _e15 = paint();
float _e19 = _group_0_binding_0.tint.x;
float _e25 = _group_0_binding_0.tint.y;
if ((((_e19 == 0.0) && (_e25 == 1.0)) || (_e15.w <= 0.002))) {
return _e15;
}
vec3 _e37 = tinted((_e15.xyz / vec3(_e15.w)));
return vec4((_e37 * _e15.w), _e15.w);
}
void main() {
vec4 position = gl_FragCoord;
vec4 _e1 = painted(position);
_fs2p_location0 = _e1;
return;
}`}});var Zn={};H(Zn,{default:()=>yt});var yt,Qn=T(()=>{yt={fragment:`#version 300 es
precision highp float;
precision highp int;
struct Orb {
vec4 head;
vec4 body;
vec4 fx;
vec4 eye;
vec4 look;
vec4 tint;
vec3 wob;
float reach;
vec3 motion;
float roll;
vec2 gear;
vec2 brow;
vec2 form;
vec2 size;
vec4 pupils;
vec3 cloth;
float time;
float seed;
float slack;
vec2 origin;
};
struct Hit {
vec3 p;
vec3 q;
vec3 b;
vec3 n;
vec3 nq;
vec3 dir;
float ao;
};
struct Ray {
vec3 origin;
vec3 dir;
};
struct Trace {
float at;
float cover;
};
const vec4 SHADOW = vec4(0.05, 0.1, 0.3, 1.0);
const bool MOONLIT = true;
const vec3 LIGHT = vec3(-0.42333376, 0.7196674, 0.55033386);
const vec3 NAVY = vec3(0.03, 0.075, 0.25);
layout(std140) uniform OrbBlock { Orb _group_0_binding_0; };
mat3x3 toHead = mat3x3(0.0);
mat3x3 spinHead = mat3x3(0.0);
float scale = 0.0;
float pixel = 0.0;
float sink = 0.0;
vec2 coord = vec2(0.0);
layout(location = 0) out vec4 _fs2p_location0;
float grow(vec3 b) {
float _e4 = _group_0_binding_0.gear.x;
return _e4;
}
float shape(vec3 q, vec3 b_1) {
vec3 n_2 = normalize(b_1);
float _e11 = _group_0_binding_0.time;
float _e23 = _group_0_binding_0.time;
float _e32 = _group_0_binding_0.wob.z;
return ((length(b_1) - 1.0) - (((0.034 * sin(((n_2.x * 3.0) + (_e11 * 1.7)))) * sin(((n_2.y * 2.7) + (_e23 * 1.3)))) * (1.0 + (_e32 * 1.1))));
}
float noise(vec3 x) {
vec3 f = vec3(0.0);
vec3 i_2 = floor(x);
f = fract(x);
vec3 _e4 = f;
vec3 _e5 = f;
vec3 _e7 = f;
f = ((_e4 * _e5) * (vec3(3.0) - (2.0 * _e7)));
vec3 a_6 = (fract(((i_2 * 0.3183099) + vec3(0.1))) * 17.0);
vec3 b_7 = (fract((((i_2 + vec3(1.0)) * 0.3183099) + vec3(0.1))) * 17.0);
vec4 X = vec4(a_6.x, b_7.x, a_6.x, b_7.x);
vec4 Y = vec4(a_6.y, a_6.y, b_7.y, b_7.y);
vec4 P = (X * Y);
vec4 S = (X + Y);
vec4 g_1 = fract(((P * a_6.z) * (S + vec4(a_6.z))));
vec4 h_3 = fract(((P * b_7.z) * (S + vec4(b_7.z))));
float _e66 = f.x;
vec4 m = mix(vec4(g_1.xz, h_3.xz), vec4(g_1.yw, h_3.yw), _e66);
float _e71 = f.y;
vec2 k_2 = mix(m.xz, m.yw, _e71);
float _e76 = f.z;
return mix(k_2.x, k_2.y, _e76);
}
float fbm(vec3 p) {
float _e1 = noise(p);
float _e9 = noise(((p * 2.03) + vec3(7.0)));
float _e18 = noise(((p * 4.1) + vec3(3.0)));
return (((_e1 * 0.55) + (_e9 * 0.28)) + (_e18 * 0.17));
}
float window(vec3 r) {
float pane = ((smoothstep(0.56, 0.7, r.y) * smoothstep(0.97, 0.88, r.y)) * smoothstep(0.52, 0.36, abs((r.x + 0.34))));
float lamp = smoothstep(0.95, 0.98, dot(r, vec3(0.7644708, 0.20385888, 0.6115766)));
return (((pane * 0.85) + (0.4 * lamp)) + (0.14 * smoothstep(-0.2, 1.0, r.y)));
}
mat2x2 rot(float a) {
float c_4 = cos(a);
float s = sin(a);
return mat2x2(vec2(c_4, -(s)), vec2(s, c_4));
}
float eye(vec3 n, float side, vec2 look, float brow) {
vec2 e = vec2(0.0);
float w = 0.0;
float h = 0.0;
float _e7 = _group_0_binding_0.eye.z;
float a_7 = (side * _e7);
vec3 f_1 = normalize(vec3(sin(a_7), 0.05, cos(a_7)));
if ((dot(n, f_1) < 0.15)) {
return 9.0;
}
vec3 r_1 = normalize(cross(vec3(0.0, 1.0, 0.0), f_1));
mat2x2 _e24 = rot(brow);
e = (_e24 * vec2(dot(n, r_1), dot(n, cross(f_1, r_1))));
float _e34 = _group_0_binding_0.eye.x;
float _e40 = _group_0_binding_0.fx.x;
w = ((_e34 * look.x) * mix(1.14, 1.0, clamp(_e40, 0.0, 1.0)));
float _e50 = _group_0_binding_0.eye.y;
float _e56 = _group_0_binding_0.fx.x;
h = max(((_e50 * look.y) * _e56), 0.02);
float _e61 = h;
float _e62 = w;
if ((_e61 < _e62)) {
vec2 _e64 = e;
e = _e64.yx;
float t_1 = w;
float _e67 = h;
w = _e67;
h = t_1;
}
float _e70 = e.y;
float _e71 = w;
float _e72 = h;
float _e74 = h;
float _e75 = w;
float _e78 = e.y;
e.y = (_e78 - clamp(_e70, (_e71 - _e72), (_e74 - _e75)));
vec2 _e80 = e;
float _e82 = w;
return (length(_e80) - _e82);
}
float eyes(vec3 n_1) {
float _e4 = _group_0_binding_0.eye.x;
if ((_e4 < 0.004)) {
return 9.0;
}
vec4 _e11 = _group_0_binding_0.look;
float _e16 = _group_0_binding_0.brow.x;
float _e17 = eye(n_1, -1.0, _e11.xy, _e16);
vec4 _e21 = _group_0_binding_0.look;
float _e26 = _group_0_binding_0.brow.y;
float _e27 = eye(n_1, 1.0, _e21.zw, _e26);
return min(_e17, _e27);
}
float inked(float e_1) {
return (1.0 - smoothstep(-0.006, 0.01, e_1));
}
vec4 shade(Hit h_1) {
vec3 film = vec3(0.0);
vec3 col = vec3(0.0);
float time = _group_0_binding_0.time;
float away = (1.0 - clamp(dot(-(h_1.dir), h_1.n), 0.0, 1.0));
float _e29 = fbm(((h_1.b * 2.0) + vec3((time * 0.12))));
float _e34 = fbm((((h_1.b * 1.5) + vec3((time * 0.1), (-(time) * 0.22), 0.0)) + vec3((_e29 * 1.6))));
float _e48 = _group_0_binding_0.fx.y;
float phase = ((((_e34 * 7.5) + (away * 5.5)) + (h_1.b.y * 1.2)) + (_e48 * 3.0));
film = (vec3(0.5) + (0.5 * cos(((phase * vec3(1.0, 1.12, 1.28)) + vec3(3.4, 2.4, 0.6)))));
vec3 _e69 = film;
vec3 _e74 = film;
film = mix(vec3(dot(_e69, vec3(0.33))), _e74, 1.45);
vec3 back = normalize(vec3(-(h_1.n.x), -(h_1.n.y), h_1.n.z));
float _e90 = window(reflect(h_1.dir, h_1.n));
float through = smoothstep(0.8, 0.95, dot(back, LIGHT));
vec3 _e100 = film;
col = mix(vec3(0.3, 0.6, 1.0), (_e100 * vec3(1.05, 0.9, 1.25)), 0.5);
vec3 _e109 = col;
col = mix(_e109, vec3(0.22, 0.46, 1.0), 0.2);
vec3 _e116 = col;
vec3 _e121 = film;
float _e128 = _group_0_binding_0.fx.z;
col = ((mix(_e116, (vec3(0.42, 0.66, 1.0) + (_e121 * 0.24)), (0.72 * _e128)) + vec3((_e90 * 0.9))) + vec3((through * 0.35)));
float _e143 = _group_0_binding_0.fx.z;
float _e160 = film.z;
float body = clamp((((((0.24 + (0.44 * _e143)) + (pow(away, 2.1) * 0.95)) + (_e90 * 0.8)) + (through * 0.3)) + (0.18 * _e160)), 0.0, 1.0);
float _e167 = eyes(normalize(h_1.q));
float _e168 = inked(_e167);
vec3 _e169 = col;
col = mix(_e169, NAVY, _e168);
vec3 _e172 = col;
return vec4(min(_e172, vec3(1.2)), max(body, _e168));
}
float hash(vec3 v) {
vec3 p_5 = (fract(((v * 0.3183099) + vec3(0.1))) * 17.0);
return fract((((p_5.x * p_5.y) * p_5.z) * ((p_5.x + p_5.y) + p_5.z)));
}
vec3 noise3_(vec3 x_1, vec2 gap) {
float _e2 = noise(x_1);
float _e6 = noise((x_1 + vec3(gap.x)));
float _e10 = noise((x_1 + vec3(gap.y)));
return vec3(_e2, _e6, _e10);
}
float smin(float a_1, float b_2, float k) {
float h_4 = (max((k - abs((a_1 - b_2))), 0.0) / k);
return (min(a_1, b_2) - (((h_4 * h_4) * k) * 0.25));
}
float cogs(vec3 b_3) {
float a_2 = 0.0;
float l_2 = length(b_3.xy);
float _e9 = _group_0_binding_0.gear.y;
a_2 = ((atan(b_3.y, b_3.x) + _e9) + 0.5236);
float _e14 = a_2;
float _e15 = a_2;
a_2 = ((_e14 - (1.0472 * floor((_e15 / 1.0472)))) - 0.5236);
float _e24 = a_2;
float _e26 = a_2;
vec2 v_1 = (l_2 * vec2(cos(_e24), abs(sin(_e26))));
vec2 k_3 = vec2((abs((v_1.x - 0.8)) - 0.18), ((v_1.y - 0.215) + (0.16 * (v_1.x - 0.8))));
float t_2 = ((length(max(k_3, vec2(0.0))) + min(max(k_3.x, k_3.y), 0.0)) - 0.045);
float _e62 = smin((l_2 - 0.76), t_2, 0.07);
float z = (length(vec3(b_3.xy, (abs(b_3.z) + 0.38))) - 1.24);
float h_5 = (max((0.16 - abs((_e62 - z))), 0.0) / 0.16);
return (max(_e62, z) + ((h_5 * h_5) * 0.04));
}
vec3 toBody(vec3 at) {
vec3 p_1 = vec3(0.0);
p_1 = at;
float _e6 = _group_0_binding_0.body.z;
float _e9 = p_1.y;
p_1.y = (_e9 + (1.0 - _e6));
float _e14 = _group_0_binding_0.body.w;
mat2x2 _e16 = rot(-(_e14));
vec3 _e17 = p_1;
vec2 leaned = (_e16 * _e17.xy);
float _e24 = _group_0_binding_0.wob.x;
float _e34 = p_1.z;
p_1 = vec3((leaned.x - (((_e24 * leaned.y) * leaned.y) * 0.16)), leaned.y, _e34);
vec3 _e36 = p_1;
vec4 _e39 = _group_0_binding_0.body;
p_1 = (_e36 / _e39.xyx);
float _e44 = sink;
float _e47 = p_1.y;
p_1.y = (_e47 - (1.0 - _e44));
vec3 _e49 = p_1;
return _e49;
}
float smax(float a_3, float b_4, float k_1) {
float _e5 = smin(-(a_3), -(b_4), k_1);
return -(_e5);
}
vec3 ramp(vec3 a_4, vec3 b_5, vec3 c, vec3 d, float at_1) {
float t_3 = (clamp(at_1, 0.0, 1.0) * 3.0);
if ((t_3 < 1.0)) {
return mix(a_4, b_5, t_3);
}
if ((t_3 < 2.0)) {
return mix(b_5, c, (t_3 - 1.0));
}
return mix(c, d, (t_3 - 2.0));
}
float cubed() {
float _e3 = _group_0_binding_0.form.x;
float _e8 = _group_0_binding_0.gear.x;
return (clamp(_e3, 0.0, 1.0) * (1.0 - _e8));
}
float peak(vec3 q_1) {
vec4 d_1 = vec4(0.0);
d_1 = max(vec4(((0.8 * abs(q_1.x)) + (0.45 * q_1.y)), ((0.8 * abs(q_1.z)) + (0.45 * q_1.y)), (-0.8 * q_1.y), (0.52 * q_1.y)), vec4(0.0001));
vec4 _e28 = d_1;
vec4 _e29 = d_1;
d_1 = (_e29 * _e28);
vec4 _e31 = d_1;
vec4 _e32 = d_1;
d_1 = (_e32 * _e31);
vec4 _e34 = d_1;
vec4 _e35 = d_1;
d_1 = (_e35 * _e34);
float _e38 = d_1.x;
float _e40 = d_1.y;
float _e43 = d_1.z;
float _e46 = d_1.w;
return (pow((((_e38 + _e40) + _e43) + _e46), 0.125) / ((0.565 * length(q_1)) + 0.0001));
}
float boxy(vec3 q_2) {
vec3 a_5 = vec3(0.0);
float form_1 = _group_0_binding_0.form.x;
if ((abs(form_1) < 0.001)) {
return 1.0;
}
if ((form_1 < 0.0)) {
float _e11 = peak(q_2);
float _e16 = _group_0_binding_0.gear.x;
return mix(1.0, _e11, (-(form_1) * (1.0 - _e16)));
}
a_5 = (abs(q_2) + vec3(0.0001));
float _e28 = a_5.x;
float _e30 = a_5.y;
float _e32 = a_5.z;
float m_1 = max(_e28, max(_e30, _e32));
vec3 _e35 = a_5;
a_5 = (_e35 / vec3(m_1));
vec3 _e38 = a_5;
vec3 _e39 = a_5;
vec3 _e41 = a_5;
a_5 = (_e41 * (_e38 * _e39));
vec3 _e43 = a_5;
vec3 _e44 = a_5;
a_5 = (_e44 * _e43);
float _e47 = a_5.x;
float _e49 = a_5.y;
float _e52 = a_5.z;
float l_3 = (m_1 * pow(((_e47 + _e49) + _e52), 0.16667));
float _e66 = _group_0_binding_0.gear.x;
return mix(1.0, (l_3 / ((0.865 * length(q_2)) + 0.0001)), (form_1 * (1.0 - _e66)));
}
void setup() {
float gear = _group_0_binding_0.gear.x;
float _e8 = _group_0_binding_0.form.x;
float _e17 = _group_0_binding_0.form.x;
sink = ((((_e8 > 0.0) ? 0.135 : -0.3) * _e17) * (1.0 - gear));
vec4 _e24 = _group_0_binding_0.head;
vec4 c_5 = cos(_e24);
vec4 _e28 = _group_0_binding_0.head;
vec4 s_1 = sin(_e28);
mat3x3 yaw = mat3x3(vec3(c_5.x, 0.0, s_1.x), vec3(0.0, 1.0, 0.0), vec3(-(s_1.x), 0.0, c_5.x));
mat3x3 pitch = mat3x3(vec3(1.0, 0.0, 0.0), vec3(0.0, c_5.y, -(s_1.y)), vec3(0.0, s_1.y, c_5.y));
mat3x3 roll = mat3x3(vec3(c_5.z, -(s_1.z), 0.0), vec3(s_1.z, c_5.z, 0.0), vec3(0.0, 0.0, 1.0));
toHead = ((roll * transpose(pitch)) * yaw);
float _e79 = _group_0_binding_0.head.w;
if ((_e79 != 0.0)) {
vec3 k_4 = vec3(-0.19081, 0.98163, 0.0);
float t_4 = (1.0 - c_5.w);
mat3x3 _e129 = toHead;
toHead = (_e129 * mat3x3(vec3((((t_4 * k_4.x) * k_4.x) + c_5.w), ((t_4 * k_4.x) * k_4.y), (s_1.w * k_4.y)), vec3(((t_4 * k_4.x) * k_4.y), (((t_4 * k_4.y) * k_4.y) + c_5.w), (-(s_1.w) * k_4.x)), vec3((-(s_1.w) * k_4.y), (s_1.w * k_4.x), c_5.w)));
}
float _e133 = _group_0_binding_0.roll;
float rc = cos(_e133);
float _e137 = _group_0_binding_0.roll;
float rs = sin(_e137);
spinHead = mat3x3(vec3(rc, rs, 0.0), vec3(-(rs), rc, 0.0), vec3(0.0, 0.0, 1.0));
mat3x3 _e152 = spinHead;
mat3x3 _e153 = toHead;
toHead = (_e153 * _e152);
float _e159 = _group_0_binding_0.body.x;
float _e163 = _group_0_binding_0.body.y;
float _e175 = _group_0_binding_0.form.x;
float _e184 = _group_0_binding_0.form.x;
scale = (((min(_e159, _e163) * 0.82) * (1.0 - (0.22 * gear))) * ((1.0 - (0.3 * clamp(_e175, 0.0, 1.0))) - (0.45 * clamp(-(_e184), 0.0, 1.0))));
return;
}
Ray camera() {
vec2 _e1 = coord;
vec2 _e6 = _group_0_binding_0.size;
float _e11 = _group_0_binding_0.size.y;
vec2 uv = (((_e1 * 2.0) - _e6) / vec2(_e11));
float _e18 = _group_0_binding_0.form.y;
float _e22 = _group_0_binding_0.size.y;
pixel = (16.83 / (_e18 * _e22));
vec3 origin = vec3(0.0, 0.5, 8.5);
vec3 f_2 = normalize((vec3(0.0, -0.02, 0.0) - origin));
vec3 r_2 = normalize(cross(f_2, vec3(0.0, 1.0, 0.0)));
float _e45 = _group_0_binding_0.form.y;
return Ray(origin, normalize((((f_2 * _e45) + (uv.x * r_2)) + (uv.y * cross(r_2, f_2)))));
}
float leave(Ray ray) {
float h_6 = _group_0_binding_0.body.y;
float _e8 = _group_0_binding_0.wob.x;
float b_8 = (((0.16 * _e8) * h_6) * h_6);
float _e16 = _group_0_binding_0.body.w;
mat2x2 _e17 = rot(_e16);
float _e19 = sink;
vec2 c_6 = (_e17 * vec2(b_8, (h_6 * (1.0 - _e19))));
float _e32 = _group_0_binding_0.body.z;
vec3 k_5 = (vec3(c_6.x, ((c_6.y - 1.0) + _e32), 0.0) - ray.origin);
float _e40 = _group_0_binding_0.reach;
float _e44 = _group_0_binding_0.body.x;
float _e52 = pixel;
float r_3 = (((_e40 * max(_e44, h_6)) + (4.0 * abs(b_8))) + (_e52 * 4.0));
float m_2 = dot(k_5, ray.dir);
float d_2 = (((r_3 * r_3) - dot(k_5, k_5)) + (m_2 * m_2));
return ((d_2 < 0.0) ? -1.0 : (m_2 + sqrt(max(d_2, 0.0))));
}
float ground(Ray ray_1) {
float t_5 = ((-1.02 - ray_1.origin.y) / ray_1.dir.y);
if ((t_5 < 0.0)) {
return 0.0;
}
vec3 g_2 = (ray_1.origin + (ray_1.dir * t_5));
float _e18 = _group_0_binding_0.body.z;
float h_7 = max(_e18, 0.0);
float _e25 = _group_0_binding_0.body.x;
vec2 e_2 = (g_2.xz / vec2((_e25 * (0.95 + (h_7 * 0.3))), (0.8 + (h_7 * 0.3))));
return ((exp((-(dot(e_2, e_2)) * 2.4)) * 0.3) / (1.0 + (h_7 * 2.2)));
}
float form(vec3 q_3, vec3 b_6) {
float _e2 = boxy(q_3);
float _e5 = shape((q_3 * _e2), (b_6 * _e2));
float _e9 = _group_0_binding_0.gear.x;
if ((_e9 <= 0.001)) {
return _e5;
}
float _e12 = cogs(b_6);
float _e23 = grow(b_6);
return mix(_e5, (_e12 + (clamp(((_e5 - length(b_6)) + 1.0), -0.13, 0.26) * 0.0)), _e23);
}
float map(vec3 p_2) {
vec3 _e1 = toBody(p_2);
mat3x3 _e3 = toHead;
float _e5 = form((_e3 * _e1), _e1);
float _e7 = scale;
return (_e5 * _e7);
}
vec3 normal(vec3 p_3) {
vec2 e_3 = vec2(0.004, -0.004);
float _e7 = map((p_3 + e_3.xyy));
float _e12 = map((p_3 + e_3.yyx));
float _e18 = map((p_3 + e_3.yxy));
float _e24 = map((p_3 + e_3.xxx));
return normalize(((((e_3.xyy * _e7) + (e_3.yyx * _e12)) + (e_3.yxy * _e18)) + (e_3.xxx * _e24)));
}
Hit surface(vec3 p_4, vec3 dir) {
vec3 _e2 = normal(p_4);
vec3 _e3 = toBody(p_4);
mat3x3 _e5 = toHead;
vec3 q_4 = (_e5 * _e3);
float _e7 = boxy(q_4);
float _e11 = map((p_4 + (_e2 * 0.16)));
float _e13 = scale;
float _e22 = map((p_4 + (_e2 * 0.4)));
float _e24 = scale;
float ao = clamp((((_e11 / (0.16 * _e13)) * 0.6) + ((_e22 / (0.4 * _e24)) * 0.4)), 0.0, 1.0);
mat3x3 _e35 = toHead;
return Hit(p_4, (q_4 * _e7), (_e3 * _e7), _e2, (_e35 * _e2), dir, ao);
}
Trace trace(Ray ray_2) {
float t = 6.6;
float nearest = 1000.0;
float at_2 = 0.0;
int i = 0;
float _e1 = leave(ray_2);
float end = min(_e1, 10.8);
float _e8 = t;
at_2 = _e8;
bool loop_init = true;
while(true) {
if (!loop_init) {
int _e35 = i;
i = (_e35 + 1);
}
loop_init = false;
int _e12 = i;
float _e15 = t;
if (((_e12 < 72) && (_e15 <= end))) {
} else {
break;
}
{
float _e20 = t;
float _e23 = map((ray_2.origin + (ray_2.dir * _e20)));
float _e24 = nearest;
if ((_e23 < _e24)) {
nearest = _e23;
float _e26 = t;
at_2 = _e26;
}
if ((_e23 < 0.0016)) {
float _e29 = t;
return Trace(_e29, 1.0);
}
float _e32 = t;
t = (_e32 + _e23);
}
}
float _e37 = at_2;
float _e39 = pixel;
float _e42 = nearest;
return Trace(_e37, (1.0 - smoothstep(0.0, (_e39 * 1.3), _e42)));
}
vec4 moonlit(vec4 c_1, Hit h_2) {
float lum = dot(c_1.xyz, vec3(0.3, 0.59, 0.11));
float rim = ((pow((1.0 - clamp(dot(h_2.n, -(h_2.dir)), 0.0, 1.0)), 2.4) * smoothstep(0.8, 0.25, lum)) * smoothstep(0.0, 0.15, (c_1.z - c_1.x)));
return vec4(mix(c_1.xyz, vec3(0.6, 0.79, 1.0), ((rim * 0.85) * c_1.w)), c_1.w);
}
vec4 paint() {
vec4 c_2 = vec4(0.0);
Ray _e0 = camera();
float _e1 = ground(_e0);
float shadow = (_e1 * 1.0);
vec4 floor_ = vec4((vec3(0.05, 0.1, 0.3) * shadow), shadow);
Trace _e10 = trace(_e0);
if ((_e10.cover <= 0.0)) {
return floor_;
}
Hit _e20 = surface((_e0.origin + (_e0.dir * _e10.at)), _e0.dir);
vec4 _e21 = shade(_e20);
c_2 = _e21;
float _e27 = _group_0_binding_0.fx.z;
if ((MOONLIT && (_e27 > 0.5))) {
vec4 _e31 = c_2;
vec4 _e32 = moonlit(_e31, _e20);
c_2 = _e32;
}
float _e34 = c_2.w;
float a_8 = (_e34 * _e10.cover);
vec4 _e37 = c_2;
return (vec4((_e37.xyz * a_8), a_8) + (floor_ * (1.0 - a_8)));
}
vec3 gamut(float l, vec2 ab) {
vec3 g = vec3(0.0);
g = vec3(((l + (0.3963 * ab.x)) + (0.2158 * ab.y)), ((l - (0.1056 * ab.x)) - (0.0639 * ab.y)), ((l - (0.0895 * ab.x)) - (1.2915 * ab.y)));
vec3 _e28 = g;
vec3 _e29 = g;
vec3 _e31 = g;
g = ((_e28 * _e29) * _e31);
vec3 _e33 = g;
vec3 _e39 = g;
vec3 _e45 = g;
return vec3(dot(_e33, vec3(4.0767, -3.3077, 0.231)), dot(_e39, vec3(-1.2684, 2.6098, -0.3413)), dot(_e45, vec3(-0.0042, -0.7034, 1.7076)));
}
bool fits(vec3 u) {
return ((min(u.x, min(u.y, u.z)) > -0.004) && (max(u.x, max(u.y, u.z)) < 1.004));
}
vec3 tinted(vec3 c_3) {
float l_1 = 0.0;
vec3 u_1 = vec3(0.0);
float lo = 0.0;
float hi = 1.0;
int i_1 = 0;
vec3 k_6 = pow(clamp(c_3, vec3(0.0), vec3(1.0)), vec3(2.2));
vec3 m_3 = pow(vec3(dot(k_6, vec3(0.4122, 0.5363, 0.0515)), dot(k_6, vec3(0.2119, 0.6807, 0.1074)), dot(k_6, vec3(0.0883, 0.2817, 0.63))), vec3(0.33333334));
l_1 = dot(m_3, vec3(0.2105, 0.7936, -0.0041));
vec2 ab_1 = vec2(dot(m_3, vec3(1.978, -2.4286, 0.4506)), dot(m_3, vec3(0.0259, 0.7828, -0.8087)));
float w_1 = smoothstep(0.015, -0.03, ab_1.y);
float _e48 = _group_0_binding_0.tint.x;
float _e52 = _group_0_binding_0.tint.w;
float _e53 = l_1;
mat2x2 _e60 = rot((_e48 - (_e52 * max(0.0, (0.62 - _e53)))));
float _e66 = _group_0_binding_0.tint.y;
vec2 turned = ((transpose(_e60) * ab_1) * _e66);
float _e68 = l_1;
float _e69 = l_1;
float _e75 = _group_0_binding_0.tint.z;
float _e77 = l_1;
l_1 = mix(_e68, pow(max(_e69, 0.001), _e75), smoothstep(0.15, 0.5, _e77));
float _e82 = l_1;
vec3 _e83 = gamut(_e82, turned);
u_1 = _e83;
vec3 _e85 = u_1;
bool _e86 = fits(_e85);
if (!(_e86)) {
bool loop_init_1 = true;
while(true) {
if (!loop_init_1) {
int _e107 = i_1;
i_1 = (_e107 + 1);
}
loop_init_1 = false;
int _e94 = i_1;
if ((_e94 < 9)) {
} else {
break;
}
{
float _e97 = lo;
float _e98 = hi;
float mid = ((_e97 + _e98) * 0.5);
float _e102 = l_1;
vec3 _e104 = gamut(_e102, (turned * mid));
bool _e105 = fits(_e104);
if (_e105) {
lo = mid;
} else {
hi = mid;
}
}
}
float _e109 = l_1;
float _e110 = lo;
vec3 _e112 = gamut(_e109, (turned * _e110));
u_1 = _e112;
}
vec3 _e113 = u_1;
return mix(c_3, pow(clamp(_e113, vec3(0.0), vec3(1.0)), vec3(0.45454547)), w_1);
}
vec4 painted(vec4 position_1) {
vec2 _e4 = _group_0_binding_0.origin;
vec2 at_3 = (position_1.xy - _e4);
float _e11 = _group_0_binding_0.size.y;
coord = vec2(at_3.x, (_e11 - at_3.y));
setup();
vec4 _e15 = paint();
float _e19 = _group_0_binding_0.tint.x;
float _e25 = _group_0_binding_0.tint.y;
if ((((_e19 == 0.0) && (_e25 == 1.0)) || (_e15.w <= 0.002))) {
return _e15;
}
vec3 _e37 = tinted((_e15.xyz / vec3(_e15.w)));
return vec4((_e37 * _e15.w), _e15.w);
}
void main() {
vec4 position = gl_FragCoord;
vec4 _e1 = painted(position);
_fs2p_location0 = _e1;
return;
}`}});var e_={};H(e_,{default:()=>wt});var wt,n_=T(()=>{wt={fragment:`#version 300 es
precision highp float;
precision highp int;
struct Orb {
vec4 head;
vec4 body;
vec4 fx;
vec4 eye;
vec4 look;
vec4 tint;
vec3 wob;
float reach;
vec3 motion;
float roll;
vec2 gear;
vec2 brow;
vec2 form;
vec2 size;
vec4 pupils;
vec3 cloth;
float time;
float seed;
float slack;
vec2 origin;
};
struct Hit {
vec3 p;
vec3 q;
vec3 b;
vec3 n;
vec3 nq;
vec3 dir;
float ao;
};
struct Ray {
vec3 origin;
vec3 dir;
};
struct Trace {
float at;
float cover;
};
const vec4 SHADOW = vec4(0.05, 0.1, 0.3, 1.0);
const bool MOONLIT = true;
const vec3 LIGHT = vec3(-0.42333376, 0.7196674, 0.55033386);
const vec3 NAVY = vec3(0.03, 0.075, 0.25);
layout(std140) uniform OrbBlock { Orb _group_0_binding_0; };
mat3x3 toHead = mat3x3(0.0);
vec2 coord = vec2(0.0);
mat3x3 spinHead = mat3x3(0.0);
float scale = 0.0;
float pixel = 0.0;
float sink = 0.0;
layout(location = 0) out vec4 _fs2p_location0;
float grow(vec3 b) {
float _e4 = _group_0_binding_0.gear.x;
return _e4;
}
float shape(vec3 q, vec3 b_1) {
vec3 n_2 = normalize(b_1);
float _e11 = _group_0_binding_0.time;
float _e23 = _group_0_binding_0.time;
float _e32 = _group_0_binding_0.wob.z;
return ((length(b_1) - 1.0) - (((0.01 * sin(((n_2.x * 2.6) + (_e11 * 1.3)))) * sin(((n_2.y * 2.3) + (_e23 * 1.1)))) * (1.0 + (_e32 * 2.0))));
}
mat2x2 rot(float a) {
float c_4 = cos(a);
float s = sin(a);
return mat2x2(vec2(c_4, -(s)), vec2(s, c_4));
}
float eye(vec3 n, float side, vec2 look, float brow) {
vec2 e = vec2(0.0);
float w = 0.0;
float h = 0.0;
float _e7 = _group_0_binding_0.eye.z;
float a_6 = (side * _e7);
vec3 f_1 = normalize(vec3(sin(a_6), 0.05, cos(a_6)));
if ((dot(n, f_1) < 0.15)) {
return 9.0;
}
vec3 r_1 = normalize(cross(vec3(0.0, 1.0, 0.0), f_1));
mat2x2 _e24 = rot(brow);
e = (_e24 * vec2(dot(n, r_1), dot(n, cross(f_1, r_1))));
float _e34 = _group_0_binding_0.eye.x;
float _e40 = _group_0_binding_0.fx.x;
w = ((_e34 * look.x) * mix(1.14, 1.0, clamp(_e40, 0.0, 1.0)));
float _e50 = _group_0_binding_0.eye.y;
float _e56 = _group_0_binding_0.fx.x;
h = max(((_e50 * look.y) * _e56), 0.02);
float _e61 = h;
float _e62 = w;
if ((_e61 < _e62)) {
vec2 _e64 = e;
e = _e64.yx;
float t_1 = w;
float _e67 = h;
w = _e67;
h = t_1;
}
float _e70 = e.y;
float _e71 = w;
float _e72 = h;
float _e74 = h;
float _e75 = w;
float _e78 = e.y;
e.y = (_e78 - clamp(_e70, (_e71 - _e72), (_e74 - _e75)));
vec2 _e80 = e;
float _e82 = w;
return (length(_e80) - _e82);
}
float eyes(vec3 n_1) {
float _e4 = _group_0_binding_0.eye.x;
if ((_e4 < 0.004)) {
return 9.0;
}
vec4 _e11 = _group_0_binding_0.look;
float _e16 = _group_0_binding_0.brow.x;
float _e17 = eye(n_1, -1.0, _e11.xy, _e16);
vec4 _e21 = _group_0_binding_0.look;
float _e26 = _group_0_binding_0.brow.y;
float _e27 = eye(n_1, 1.0, _e21.zw, _e26);
return min(_e17, _e27);
}
float inked(float e_1) {
return (1.0 - smoothstep(-0.006, 0.01, e_1));
}
vec4 shade(Hit h_1) {
vec3 glow = vec3(0.0);
int i = 0;
vec3 col = vec3(0.0);
float facing = clamp(dot(-(h_1.dir), h_1.n), 0.0, 1.0);
mat3x3 _e7 = toHead;
vec3 into = normalize((_e7 * refract(h_1.dir, h_1.n, 0.8)));
float stride = (max((-2.0 * dot(h_1.q, into)), 0.0) / 18.0);
vec2 _e23 = coord;
float jitter = fract((52.98 * fract(dot(_e23, vec2(0.0671, 0.00584)))));
bool loop_init = true;
while(true) {
if (!loop_init) {
int _e118 = i;
i = (_e118 + 1);
}
loop_init = false;
int _e37 = i;
if ((_e37 < 18)) {
} else {
break;
}
{
int _e42 = i;
vec3 x_2 = (h_1.q + ((into * stride) * (float(_e42) + jitter)));
float _e52 = _group_0_binding_0.time;
float _e66 = _group_0_binding_0.time;
float lift = ((-0.46 + (0.07 * sin(((x_2.x * 1.7) + (_e52 * 0.42))))) + (0.05 * sin(((x_2.z * 2.1) - (_e66 * 0.31)))));
float rise = ((x_2.y - lift) * mix(2.6, 1.3, step(x_2.y, lift)));
float _e108 = _group_0_binding_0.motion.x;
vec3 _e115 = glow;
glow = (_e115 + ((((mix(vec3(0.12, 0.34, 1.0), vec3(0.5, 0.8, 1.0), exp(((-(rise) * rise) * 3.0))) * exp((-(rise) * rise))) * smoothstep(1.02, 0.6, length(x_2))) * (1.5 + (1.2 * _e108))) * stride));
}
}
float _e122 = eyes(normalize(h_1.q));
col = mix(vec3(0.022, 0.055, 0.3), vec3(0.085, 0.22, 0.76), clamp((0.4 - (0.62 * h_1.n.y)), 0.0, 1.0));
vec3 _e140 = col;
vec3 _e144 = glow;
vec3 _e153 = col;
col = (_e153 + ((vec3(1.0) - _e140) * (vec3(1.0) - exp((-(_e144) * 1.15)))));
vec3 _e155 = col;
col = mix(_e155, vec3(0.5, 0.74, 1.0), (pow((1.0 - facing), 2.6) * 0.75));
vec3 r_2 = reflect(h_1.dir, h_1.n);
vec3 _e201 = col;
col = (_e201 + (vec3(0.75, 0.88, 1.0) * ((((0.26 * smoothstep(0.35, 0.95, r_2.y)) * smoothstep(0.2, 0.9, facing)) * smoothstep(0.75, 0.1, abs((r_2.x + 0.25)))) + (0.5 * pow(clamp(dot(r_2, LIGHT), 0.0, 1.0), 70.0)))));
float _e203 = inked(_e122);
vec3 _e218 = col;
col = (_e218 + ((vec3(0.187, 0.2652, 0.34) * exp((-(max(_e122, 0.0)) * 20.0))) * (1.0 - _e203)));
vec3 _e220 = col;
col = mix(_e220, vec3(0.97, 0.99, 1.0), _e203);
vec3 _e226 = col;
return vec4(min(_e226, vec3(1.0)), 1.0);
}
float hash(vec3 v) {
vec3 p_5 = (fract(((v * 0.3183099) + vec3(0.1))) * 17.0);
return fract((((p_5.x * p_5.y) * p_5.z) * ((p_5.x + p_5.y) + p_5.z)));
}
float noise(vec3 x) {
vec3 f = vec3(0.0);
vec3 i_3 = floor(x);
f = fract(x);
vec3 _e4 = f;
vec3 _e5 = f;
vec3 _e7 = f;
f = ((_e4 * _e5) * (vec3(3.0) - (2.0 * _e7)));
vec3 a_7 = (fract(((i_3 * 0.3183099) + vec3(0.1))) * 17.0);
vec3 b_7 = (fract((((i_3 + vec3(1.0)) * 0.3183099) + vec3(0.1))) * 17.0);
vec4 X = vec4(a_7.x, b_7.x, a_7.x, b_7.x);
vec4 Y = vec4(a_7.y, a_7.y, b_7.y, b_7.y);
vec4 P = (X * Y);
vec4 S = (X + Y);
vec4 g_1 = fract(((P * a_7.z) * (S + vec4(a_7.z))));
vec4 h_3 = fract(((P * b_7.z) * (S + vec4(b_7.z))));
float _e66 = f.x;
vec4 m = mix(vec4(g_1.xz, h_3.xz), vec4(g_1.yw, h_3.yw), _e66);
float _e71 = f.y;
vec2 k_2 = mix(m.xz, m.yw, _e71);
float _e76 = f.z;
return mix(k_2.x, k_2.y, _e76);
}
vec3 noise3_(vec3 x_1, vec2 gap) {
float _e2 = noise(x_1);
float _e6 = noise((x_1 + vec3(gap.x)));
float _e10 = noise((x_1 + vec3(gap.y)));
return vec3(_e2, _e6, _e10);
}
float fbm(vec3 p) {
float _e1 = noise(p);
float _e9 = noise(((p * 2.03) + vec3(7.0)));
float _e18 = noise(((p * 4.1) + vec3(3.0)));
return (((_e1 * 0.55) + (_e9 * 0.28)) + (_e18 * 0.17));
}
float smin(float a_1, float b_2, float k) {
float h_4 = (max((k - abs((a_1 - b_2))), 0.0) / k);
return (min(a_1, b_2) - (((h_4 * h_4) * k) * 0.25));
}
float cogs(vec3 b_3) {
float a_2 = 0.0;
float l_2 = length(b_3.xy);
float _e9 = _group_0_binding_0.gear.y;
a_2 = ((atan(b_3.y, b_3.x) + _e9) + 0.5236);
float _e14 = a_2;
float _e15 = a_2;
a_2 = ((_e14 - (1.0472 * floor((_e15 / 1.0472)))) - 0.5236);
float _e24 = a_2;
float _e26 = a_2;
vec2 v_1 = (l_2 * vec2(cos(_e24), abs(sin(_e26))));
vec2 k_3 = vec2((abs((v_1.x - 0.8)) - 0.18), ((v_1.y - 0.215) + (0.16 * (v_1.x - 0.8))));
float t_2 = ((length(max(k_3, vec2(0.0))) + min(max(k_3.x, k_3.y), 0.0)) - 0.045);
float _e62 = smin((l_2 - 0.76), t_2, 0.07);
float z = (length(vec3(b_3.xy, (abs(b_3.z) + 0.38))) - 1.24);
float h_5 = (max((0.16 - abs((_e62 - z))), 0.0) / 0.16);
return (max(_e62, z) + ((h_5 * h_5) * 0.04));
}
vec3 toBody(vec3 at) {
vec3 p_1 = vec3(0.0);
p_1 = at;
float _e6 = _group_0_binding_0.body.z;
float _e9 = p_1.y;
p_1.y = (_e9 + (1.0 - _e6));
float _e14 = _group_0_binding_0.body.w;
mat2x2 _e16 = rot(-(_e14));
vec3 _e17 = p_1;
vec2 leaned = (_e16 * _e17.xy);
float _e24 = _group_0_binding_0.wob.x;
float _e34 = p_1.z;
p_1 = vec3((leaned.x - (((_e24 * leaned.y) * leaned.y) * 0.16)), leaned.y, _e34);
vec3 _e36 = p_1;
vec4 _e39 = _group_0_binding_0.body;
p_1 = (_e36 / _e39.xyx);
float _e44 = sink;
float _e47 = p_1.y;
p_1.y = (_e47 - (1.0 - _e44));
vec3 _e49 = p_1;
return _e49;
}
float smax(float a_3, float b_4, float k_1) {
float _e5 = smin(-(a_3), -(b_4), k_1);
return -(_e5);
}
vec3 ramp(vec3 a_4, vec3 b_5, vec3 c, vec3 d, float at_1) {
float t_3 = (clamp(at_1, 0.0, 1.0) * 3.0);
if ((t_3 < 1.0)) {
return mix(a_4, b_5, t_3);
}
if ((t_3 < 2.0)) {
return mix(b_5, c, (t_3 - 1.0));
}
return mix(c, d, (t_3 - 2.0));
}
float window(vec3 r) {
float pane = ((smoothstep(0.56, 0.7, r.y) * smoothstep(0.97, 0.88, r.y)) * smoothstep(0.52, 0.36, abs((r.x + 0.34))));
float lamp = smoothstep(0.95, 0.98, dot(r, vec3(0.7644708, 0.20385888, 0.6115766)));
return (((pane * 0.85) + (0.4 * lamp)) + (0.14 * smoothstep(-0.2, 1.0, r.y)));
}
float cubed() {
float _e3 = _group_0_binding_0.form.x;
float _e8 = _group_0_binding_0.gear.x;
return (clamp(_e3, 0.0, 1.0) * (1.0 - _e8));
}
float peak(vec3 q_1) {
vec4 d_1 = vec4(0.0);
d_1 = max(vec4(((0.8 * abs(q_1.x)) + (0.45 * q_1.y)), ((0.8 * abs(q_1.z)) + (0.45 * q_1.y)), (-0.8 * q_1.y), (0.52 * q_1.y)), vec4(0.0001));
vec4 _e28 = d_1;
vec4 _e29 = d_1;
d_1 = (_e29 * _e28);
vec4 _e31 = d_1;
vec4 _e32 = d_1;
d_1 = (_e32 * _e31);
vec4 _e34 = d_1;
vec4 _e35 = d_1;
d_1 = (_e35 * _e34);
float _e38 = d_1.x;
float _e40 = d_1.y;
float _e43 = d_1.z;
float _e46 = d_1.w;
return (pow((((_e38 + _e40) + _e43) + _e46), 0.125) / ((0.565 * length(q_1)) + 0.0001));
}
float boxy(vec3 q_2) {
vec3 a_5 = vec3(0.0);
float form_1 = _group_0_binding_0.form.x;
if ((abs(form_1) < 0.001)) {
return 1.0;
}
if ((form_1 < 0.0)) {
float _e11 = peak(q_2);
float _e16 = _group_0_binding_0.gear.x;
return mix(1.0, _e11, (-(form_1) * (1.0 - _e16)));
}
a_5 = (abs(q_2) + vec3(0.0001));
float _e28 = a_5.x;
float _e30 = a_5.y;
float _e32 = a_5.z;
float m_1 = max(_e28, max(_e30, _e32));
vec3 _e35 = a_5;
a_5 = (_e35 / vec3(m_1));
vec3 _e38 = a_5;
vec3 _e39 = a_5;
vec3 _e41 = a_5;
a_5 = (_e41 * (_e38 * _e39));
vec3 _e43 = a_5;
vec3 _e44 = a_5;
a_5 = (_e44 * _e43);
float _e47 = a_5.x;
float _e49 = a_5.y;
float _e52 = a_5.z;
float l_3 = (m_1 * pow(((_e47 + _e49) + _e52), 0.16667));
float _e66 = _group_0_binding_0.gear.x;
return mix(1.0, (l_3 / ((0.865 * length(q_2)) + 0.0001)), (form_1 * (1.0 - _e66)));
}
void setup() {
float gear = _group_0_binding_0.gear.x;
float _e8 = _group_0_binding_0.form.x;
float _e17 = _group_0_binding_0.form.x;
sink = ((((_e8 > 0.0) ? 0.135 : -0.3) * _e17) * (1.0 - gear));
vec4 _e24 = _group_0_binding_0.head;
vec4 c_5 = cos(_e24);
vec4 _e28 = _group_0_binding_0.head;
vec4 s_1 = sin(_e28);
mat3x3 yaw = mat3x3(vec3(c_5.x, 0.0, s_1.x), vec3(0.0, 1.0, 0.0), vec3(-(s_1.x), 0.0, c_5.x));
mat3x3 pitch = mat3x3(vec3(1.0, 0.0, 0.0), vec3(0.0, c_5.y, -(s_1.y)), vec3(0.0, s_1.y, c_5.y));
mat3x3 roll = mat3x3(vec3(c_5.z, -(s_1.z), 0.0), vec3(s_1.z, c_5.z, 0.0), vec3(0.0, 0.0, 1.0));
toHead = ((roll * transpose(pitch)) * yaw);
float _e79 = _group_0_binding_0.head.w;
if ((_e79 != 0.0)) {
vec3 k_4 = vec3(-0.19081, 0.98163, 0.0);
float t_4 = (1.0 - c_5.w);
mat3x3 _e129 = toHead;
toHead = (_e129 * mat3x3(vec3((((t_4 * k_4.x) * k_4.x) + c_5.w), ((t_4 * k_4.x) * k_4.y), (s_1.w * k_4.y)), vec3(((t_4 * k_4.x) * k_4.y), (((t_4 * k_4.y) * k_4.y) + c_5.w), (-(s_1.w) * k_4.x)), vec3((-(s_1.w) * k_4.y), (s_1.w * k_4.x), c_5.w)));
}
float _e133 = _group_0_binding_0.roll;
float rc = cos(_e133);
float _e137 = _group_0_binding_0.roll;
float rs = sin(_e137);
spinHead = mat3x3(vec3(rc, rs, 0.0), vec3(-(rs), rc, 0.0), vec3(0.0, 0.0, 1.0));
mat3x3 _e152 = spinHead;
mat3x3 _e153 = toHead;
toHead = (_e153 * _e152);
float _e159 = _group_0_binding_0.body.x;
float _e163 = _group_0_binding_0.body.y;
float _e175 = _group_0_binding_0.form.x;
float _e184 = _group_0_binding_0.form.x;
scale = (((min(_e159, _e163) * 0.82) * (1.0 - (0.22 * gear))) * ((1.0 - (0.3 * clamp(_e175, 0.0, 1.0))) - (0.45 * clamp(-(_e184), 0.0, 1.0))));
return;
}
Ray camera() {
vec2 _e1 = coord;
vec2 _e6 = _group_0_binding_0.size;
float _e11 = _group_0_binding_0.size.y;
vec2 uv = (((_e1 * 2.0) - _e6) / vec2(_e11));
float _e18 = _group_0_binding_0.form.y;
float _e22 = _group_0_binding_0.size.y;
pixel = (16.83 / (_e18 * _e22));
vec3 origin = vec3(0.0, 0.5, 8.5);
vec3 f_2 = normalize((vec3(0.0, -0.02, 0.0) - origin));
vec3 r_3 = normalize(cross(f_2, vec3(0.0, 1.0, 0.0)));
float _e45 = _group_0_binding_0.form.y;
return Ray(origin, normalize((((f_2 * _e45) + (uv.x * r_3)) + (uv.y * cross(r_3, f_2)))));
}
float leave(Ray ray) {
float h_6 = _group_0_binding_0.body.y;
float _e8 = _group_0_binding_0.wob.x;
float b_8 = (((0.16 * _e8) * h_6) * h_6);
float _e16 = _group_0_binding_0.body.w;
mat2x2 _e17 = rot(_e16);
float _e19 = sink;
vec2 c_6 = (_e17 * vec2(b_8, (h_6 * (1.0 - _e19))));
float _e32 = _group_0_binding_0.body.z;
vec3 k_5 = (vec3(c_6.x, ((c_6.y - 1.0) + _e32), 0.0) - ray.origin);
float _e40 = _group_0_binding_0.reach;
float _e44 = _group_0_binding_0.body.x;
float _e52 = pixel;
float r_4 = (((_e40 * max(_e44, h_6)) + (4.0 * abs(b_8))) + (_e52 * 4.0));
float m_2 = dot(k_5, ray.dir);
float d_2 = (((r_4 * r_4) - dot(k_5, k_5)) + (m_2 * m_2));
return ((d_2 < 0.0) ? -1.0 : (m_2 + sqrt(max(d_2, 0.0))));
}
float ground(Ray ray_1) {
float t_5 = ((-1.02 - ray_1.origin.y) / ray_1.dir.y);
if ((t_5 < 0.0)) {
return 0.0;
}
vec3 g_2 = (ray_1.origin + (ray_1.dir * t_5));
float _e18 = _group_0_binding_0.body.z;
float h_7 = max(_e18, 0.0);
float _e25 = _group_0_binding_0.body.x;
vec2 e_2 = (g_2.xz / vec2((_e25 * (0.95 + (h_7 * 0.3))), (0.8 + (h_7 * 0.3))));
return ((exp((-(dot(e_2, e_2)) * 2.4)) * 0.3) / (1.0 + (h_7 * 2.2)));
}
float form(vec3 q_3, vec3 b_6) {
float _e2 = boxy(q_3);
float _e5 = shape((q_3 * _e2), (b_6 * _e2));
float _e9 = _group_0_binding_0.gear.x;
if ((_e9 <= 0.001)) {
return _e5;
}
float _e12 = cogs(b_6);
float _e23 = grow(b_6);
return mix(_e5, (_e12 + (clamp(((_e5 - length(b_6)) + 1.0), -0.13, 0.26) * 0.0)), _e23);
}
float map(vec3 p_2) {
vec3 _e1 = toBody(p_2);
mat3x3 _e3 = toHead;
float _e5 = form((_e3 * _e1), _e1);
float _e7 = scale;
return (_e5 * _e7);
}
vec3 normal(vec3 p_3) {
vec2 e_3 = vec2(0.004, -0.004);
float _e7 = map((p_3 + e_3.xyy));
float _e12 = map((p_3 + e_3.yyx));
float _e18 = map((p_3 + e_3.yxy));
float _e24 = map((p_3 + e_3.xxx));
return normalize(((((e_3.xyy * _e7) + (e_3.yyx * _e12)) + (e_3.yxy * _e18)) + (e_3.xxx * _e24)));
}
Hit surface(vec3 p_4, vec3 dir) {
vec3 _e2 = normal(p_4);
vec3 _e3 = toBody(p_4);
mat3x3 _e5 = toHead;
vec3 q_4 = (_e5 * _e3);
float _e7 = boxy(q_4);
float _e11 = map((p_4 + (_e2 * 0.16)));
float _e13 = scale;
float _e22 = map((p_4 + (_e2 * 0.4)));
float _e24 = scale;
float ao = clamp((((_e11 / (0.16 * _e13)) * 0.6) + ((_e22 / (0.4 * _e24)) * 0.4)), 0.0, 1.0);
mat3x3 _e35 = toHead;
return Hit(p_4, (q_4 * _e7), (_e3 * _e7), _e2, (_e35 * _e2), dir, ao);
}
Trace trace(Ray ray_2) {
float t = 6.6;
float nearest = 1000.0;
float at_2 = 0.0;
int i_1 = 0;
float _e1 = leave(ray_2);
float end = min(_e1, 10.8);
float _e8 = t;
at_2 = _e8;
bool loop_init_1 = true;
while(true) {
if (!loop_init_1) {
int _e35 = i_1;
i_1 = (_e35 + 1);
}
loop_init_1 = false;
int _e12 = i_1;
float _e15 = t;
if (((_e12 < 72) && (_e15 <= end))) {
} else {
break;
}
{
float _e20 = t;
float _e23 = map((ray_2.origin + (ray_2.dir * _e20)));
float _e24 = nearest;
if ((_e23 < _e24)) {
nearest = _e23;
float _e26 = t;
at_2 = _e26;
}
if ((_e23 < 0.0016)) {
float _e29 = t;
return Trace(_e29, 1.0);
}
float _e32 = t;
t = (_e32 + _e23);
}
}
float _e37 = at_2;
float _e39 = pixel;
float _e42 = nearest;
return Trace(_e37, (1.0 - smoothstep(0.0, (_e39 * 1.3), _e42)));
}
vec4 moonlit(vec4 c_1, Hit h_2) {
float lum = dot(c_1.xyz, vec3(0.3, 0.59, 0.11));
float rim = ((pow((1.0 - clamp(dot(h_2.n, -(h_2.dir)), 0.0, 1.0)), 2.4) * smoothstep(0.8, 0.25, lum)) * smoothstep(0.0, 0.15, (c_1.z - c_1.x)));
return vec4(mix(c_1.xyz, vec3(0.6, 0.79, 1.0), ((rim * 0.85) * c_1.w)), c_1.w);
}
vec4 paint() {
vec4 c_2 = vec4(0.0);
Ray _e0 = camera();
float _e1 = ground(_e0);
float shadow = (_e1 * 1.0);
vec4 floor_ = vec4((vec3(0.05, 0.1, 0.3) * shadow), shadow);
Trace _e10 = trace(_e0);
if ((_e10.cover <= 0.0)) {
return floor_;
}
Hit _e20 = surface((_e0.origin + (_e0.dir * _e10.at)), _e0.dir);
vec4 _e21 = shade(_e20);
c_2 = _e21;
float _e27 = _group_0_binding_0.fx.z;
if ((MOONLIT && (_e27 > 0.5))) {
vec4 _e31 = c_2;
vec4 _e32 = moonlit(_e31, _e20);
c_2 = _e32;
}
float _e34 = c_2.w;
float a_8 = (_e34 * _e10.cover);
vec4 _e37 = c_2;
return (vec4((_e37.xyz * a_8), a_8) + (floor_ * (1.0 - a_8)));
}
vec3 gamut(float l, vec2 ab) {
vec3 g = vec3(0.0);
g = vec3(((l + (0.3963 * ab.x)) + (0.2158 * ab.y)), ((l - (0.1056 * ab.x)) - (0.0639 * ab.y)), ((l - (0.0895 * ab.x)) - (1.2915 * ab.y)));
vec3 _e28 = g;
vec3 _e29 = g;
vec3 _e31 = g;
g = ((_e28 * _e29) * _e31);
vec3 _e33 = g;
vec3 _e39 = g;
vec3 _e45 = g;
return vec3(dot(_e33, vec3(4.0767, -3.3077, 0.231)), dot(_e39, vec3(-1.2684, 2.6098, -0.3413)), dot(_e45, vec3(-0.0042, -0.7034, 1.7076)));
}
bool fits(vec3 u) {
return ((min(u.x, min(u.y, u.z)) > -0.004) && (max(u.x, max(u.y, u.z)) < 1.004));
}
vec3 tinted(vec3 c_3) {
float l_1 = 0.0;
vec3 u_1 = vec3(0.0);
float lo = 0.0;
float hi = 1.0;
int i_2 = 0;
vec3 k_6 = pow(clamp(c_3, vec3(0.0), vec3(1.0)), vec3(2.2));
vec3 m_3 = pow(vec3(dot(k_6, vec3(0.4122, 0.5363, 0.0515)), dot(k_6, vec3(0.2119, 0.6807, 0.1074)), dot(k_6, vec3(0.0883, 0.2817, 0.63))), vec3(0.33333334));
l_1 = dot(m_3, vec3(0.2105, 0.7936, -0.0041));
vec2 ab_1 = vec2(dot(m_3, vec3(1.978, -2.4286, 0.4506)), dot(m_3, vec3(0.0259, 0.7828, -0.8087)));
float w_1 = smoothstep(0.015, -0.03, ab_1.y);
float _e48 = _group_0_binding_0.tint.x;
float _e52 = _group_0_binding_0.tint.w;
float _e53 = l_1;
mat2x2 _e60 = rot((_e48 - (_e52 * max(0.0, (0.62 - _e53)))));
float _e66 = _group_0_binding_0.tint.y;
vec2 turned = ((transpose(_e60) * ab_1) * _e66);
float _e68 = l_1;
float _e69 = l_1;
float _e75 = _group_0_binding_0.tint.z;
float _e77 = l_1;
l_1 = mix(_e68, pow(max(_e69, 0.001), _e75), smoothstep(0.15, 0.5, _e77));
float _e82 = l_1;
vec3 _e83 = gamut(_e82, turned);
u_1 = _e83;
vec3 _e85 = u_1;
bool _e86 = fits(_e85);
if (!(_e86)) {
bool loop_init_2 = true;
while(true) {
if (!loop_init_2) {
int _e107 = i_2;
i_2 = (_e107 + 1);
}
loop_init_2 = false;
int _e94 = i_2;
if ((_e94 < 9)) {
} else {
break;
}
{
float _e97 = lo;
float _e98 = hi;
float mid = ((_e97 + _e98) * 0.5);
float _e102 = l_1;
vec3 _e104 = gamut(_e102, (turned * mid));
bool _e105 = fits(_e104);
if (_e105) {
lo = mid;
} else {
hi = mid;
}
}
}
float _e109 = l_1;
float _e110 = lo;
vec3 _e112 = gamut(_e109, (turned * _e110));
u_1 = _e112;
}
vec3 _e113 = u_1;
return mix(c_3, pow(clamp(_e113, vec3(0.0), vec3(1.0)), vec3(0.45454547)), w_1);
}
vec4 painted(vec4 position_1) {
vec2 _e4 = _group_0_binding_0.origin;
vec2 at_3 = (position_1.xy - _e4);
float _e11 = _group_0_binding_0.size.y;
coord = vec2(at_3.x, (_e11 - at_3.y));
setup();
vec4 _e15 = paint();
float _e19 = _group_0_binding_0.tint.x;
float _e25 = _group_0_binding_0.tint.y;
if ((((_e19 == 0.0) && (_e25 == 1.0)) || (_e15.w <= 0.002))) {
return _e15;
}
vec3 _e37 = tinted((_e15.xyz / vec3(_e15.w)));
return vec4((_e37 * _e15.w), _e15.w);
}
void main() {
vec4 position = gl_FragCoord;
vec4 _e1 = painted(position);
_fs2p_location0 = _e1;
return;
}`}});var __={};H(__,{default:()=>kt});var kt,t_=T(()=>{kt={fragment:`#version 300 es
precision highp float;
precision highp int;
struct Fur {
vec4 color;
float depth;
};
struct Orb {
vec4 head;
vec4 body;
vec4 fx;
vec4 eye;
vec4 look;
vec4 tint;
vec3 wob;
float reach;
vec3 motion;
float roll;
vec2 gear;
vec2 brow;
vec2 form;
vec2 size;
vec4 pupils;
vec3 cloth;
float time;
float seed;
float slack;
vec2 origin;
};
struct Hit {
vec3 p;
vec3 q;
vec3 b;
vec3 n;
vec3 nq;
vec3 dir;
float ao;
};
struct Ray {
vec3 origin;
vec3 dir;
};
struct Trace {
float at;
float cover;
};
const vec4 SHADOW = vec4(0.05, 0.1, 0.3, 1.0);
const bool MOONLIT = true;
const vec3 LIGHT = vec3(-0.42333376, 0.7196674, 0.55033386);
const vec3 NAVY = vec3(0.03, 0.075, 0.25);
float depth = 0.0;
layout(std140) uniform OrbBlock { Orb _group_0_binding_0; };
vec2 coord = vec2(0.0);
float sink = 0.0;
mat3x3 toHead = mat3x3(0.0);
mat3x3 spinHead = mat3x3(0.0);
float scale = 0.0;
float pixel = 0.0;
layout(location = 0) out vec4 _fs2p_location0;
float smin(float a, float b, float k) {
float h_3 = (max((k - abs((a - b))), 0.0) / k);
return (min(a, b) - (((h_3 * h_3) * k) * 0.25));
}
float cogs(vec3 b_1) {
float a_1 = 0.0;
float l_2 = length(b_1.xy);
float _e9 = _group_0_binding_0.gear.y;
a_1 = ((atan(b_1.y, b_1.x) + _e9) + 0.5236);
float _e14 = a_1;
float _e15 = a_1;
a_1 = ((_e14 - (1.0472 * floor((_e15 / 1.0472)))) - 0.5236);
float _e24 = a_1;
float _e26 = a_1;
vec2 v_1 = (l_2 * vec2(cos(_e24), abs(sin(_e26))));
vec2 k_2 = vec2((abs((v_1.x - 0.8)) - 0.18), ((v_1.y - 0.215) + (0.16 * (v_1.x - 0.8))));
float t_1 = ((length(max(k_2, vec2(0.0))) + min(max(k_2.x, k_2.y), 0.0)) - 0.045);
float _e62 = smin((l_2 - 0.76), t_1, 0.07);
float z = (length(vec3(b_1.xy, (abs(b_1.z) + 0.38))) - 1.24);
float h_4 = (max((0.16 - abs((_e62 - z))), 0.0) / 0.16);
return (max(_e62, z) + ((h_4 * h_4) * 0.04));
}
mat2x2 rot(float a_2) {
float c_4 = cos(a_2);
float s = sin(a_2);
return mat2x2(vec2(c_4, -(s)), vec2(s, c_4));
}
float eye(vec3 n, float side, vec2 look, float brow) {
vec2 e = vec2(0.0);
float w = 0.0;
float h = 0.0;
float _e7 = _group_0_binding_0.eye.z;
float a_6 = (side * _e7);
vec3 f_1 = normalize(vec3(sin(a_6), 0.05, cos(a_6)));
if ((dot(n, f_1) < 0.15)) {
return 9.0;
}
vec3 r_1 = normalize(cross(vec3(0.0, 1.0, 0.0), f_1));
mat2x2 _e24 = rot(brow);
e = (_e24 * vec2(dot(n, r_1), dot(n, cross(f_1, r_1))));
float _e34 = _group_0_binding_0.eye.x;
float _e40 = _group_0_binding_0.fx.x;
w = ((_e34 * look.x) * mix(1.14, 1.0, clamp(_e40, 0.0, 1.0)));
float _e50 = _group_0_binding_0.eye.y;
float _e56 = _group_0_binding_0.fx.x;
h = max(((_e50 * look.y) * _e56), 0.02);
float _e61 = h;
float _e62 = w;
if ((_e61 < _e62)) {
vec2 _e64 = e;
e = _e64.yx;
float t_2 = w;
float _e67 = h;
w = _e67;
h = t_2;
}
float _e70 = e.y;
float _e71 = w;
float _e72 = h;
float _e74 = h;
float _e75 = w;
float _e78 = e.y;
e.y = (_e78 - clamp(_e70, (_e71 - _e72), (_e74 - _e75)));
vec2 _e80 = e;
float _e82 = w;
return (length(_e80) - _e82);
}
float eyes(vec3 n_1) {
float _e4 = _group_0_binding_0.eye.x;
if ((_e4 < 0.004)) {
return 9.0;
}
vec4 _e11 = _group_0_binding_0.look;
float _e16 = _group_0_binding_0.brow.x;
float _e17 = eye(n_1, -1.0, _e11.xy, _e16);
vec4 _e21 = _group_0_binding_0.look;
float _e26 = _group_0_binding_0.brow.y;
float _e27 = eye(n_1, 1.0, _e21.zw, _e26);
return min(_e17, _e27);
}
float button(vec3 q, vec3 b_2) {
float height = 0.0;
float l_3 = length(q);
height = (l_3 - 0.9);
float _e9 = _group_0_binding_0.gear.x;
if ((_e9 > 0.001)) {
float _e12 = height;
float _e13 = cogs(b_2);
float _e19 = _group_0_binding_0.gear.x;
height = mix(_e12, (_e13 + 0.064), _e19);
}
float _e23 = eyes((q / vec3(l_3)));
float _e28 = height;
return (length(max(vec2(((_e23 * 0.92) + 0.05), abs(_e28)), vec2(0.0))) - 0.05);
}
float onEye(vec3 q_1, vec3 b_3) {
float _e2 = button(q_1, b_3);
return step(_e2, 0.012);
}
float peak(vec3 q_2) {
vec4 d = vec4(0.0);
d = max(vec4(((0.8 * abs(q_2.x)) + (0.45 * q_2.y)), ((0.8 * abs(q_2.z)) + (0.45 * q_2.y)), (-0.8 * q_2.y), (0.52 * q_2.y)), vec4(0.0001));
vec4 _e28 = d;
vec4 _e29 = d;
d = (_e29 * _e28);
vec4 _e31 = d;
vec4 _e32 = d;
d = (_e32 * _e31);
vec4 _e34 = d;
vec4 _e35 = d;
d = (_e35 * _e34);
float _e38 = d.x;
float _e40 = d.y;
float _e43 = d.z;
float _e46 = d.w;
return (pow((((_e38 + _e40) + _e43) + _e46), 0.125) / ((0.565 * length(q_2)) + 0.0001));
}
float boxy(vec3 q_3) {
vec3 a_3 = vec3(0.0);
float form_1 = _group_0_binding_0.form.x;
if ((abs(form_1) < 0.001)) {
return 1.0;
}
if ((form_1 < 0.0)) {
float _e11 = peak(q_3);
float _e16 = _group_0_binding_0.gear.x;
return mix(1.0, _e11, (-(form_1) * (1.0 - _e16)));
}
a_3 = (abs(q_3) + vec3(0.0001));
float _e28 = a_3.x;
float _e30 = a_3.y;
float _e32 = a_3.z;
float m = max(_e28, max(_e30, _e32));
vec3 _e35 = a_3;
a_3 = (_e35 / vec3(m));
vec3 _e38 = a_3;
vec3 _e39 = a_3;
vec3 _e41 = a_3;
a_3 = (_e41 * (_e38 * _e39));
vec3 _e43 = a_3;
vec3 _e44 = a_3;
a_3 = (_e44 * _e43);
float _e47 = a_3.x;
float _e49 = a_3.y;
float _e52 = a_3.z;
float l_4 = (m * pow(((_e47 + _e49) + _e52), 0.16667));
float _e66 = _group_0_binding_0.gear.x;
return mix(1.0, (l_4 / ((0.865 * length(q_3)) + 0.0001)), (form_1 * (1.0 - _e66)));
}
float form(vec3 q_4, vec3 b_4) {
float _e2 = boxy(q_4);
float fur = (length((q_4 * _e2)) - 0.76);
float gear = _group_0_binding_0.gear.x;
float _e11 = cogs(b_4);
float d_2 = mix(fur, (_e11 + (clamp(((fur - length(b_4)) + 1.0), -0.13, 0.26) * 0.36)), gear);
float _e28 = button((q_4 * _e2), (b_4 * _e2));
return min(((gear > 0.001) ? d_2 : fur), _e28);
}
vec4 shade(Hit h_1) {
float _e3 = onEye(h_1.q, h_1.b);
float _e8 = _group_0_binding_0.body.z;
vec3 away = normalize((h_1.p - vec3(0.0, _e8, 0.0)));
vec3 toEye = (h_1.p - vec3(0.0, 0.5, 8.5));
float _e24 = _group_0_binding_0.body.y;
float _e30 = _group_0_binding_0.body.z;
vec3 outward = normalize((h_1.p - vec3(0.0, ((_e24 - 1.0) + _e30), 0.0)));
depth = clamp((((length(toEye) - 6.0) / 5.0) - ((0.11 * _e3) * smoothstep(-0.1, 0.06, -(dot(outward, h_1.dir))))), 0.0, 1.0);
vec3 skin = mix(vec3(0.24, 0.39, 0.78), vec3(0.4, 0.58, 0.93), clamp(((dot(away, LIGHT) * 0.5) + 0.5), 0.0, 1.0));
vec3 r_2 = reflect(h_1.dir, normalize(mix(away, h_1.n, 0.5)));
float edge = clamp((1.0 + dot(h_1.dir, away)), 0.0, 1.0);
float _e98 = _group_0_binding_0.fx.x;
vec3 bead = (((NAVY * (1.0 + ((0.7 * edge) * edge))) + vec3(((0.75 * smoothstep(0.955, 0.985, dot(r_2, LIGHT))) * smoothstep(0.35, 0.8, _e98)))) + vec3((0.1 * pow(clamp(dot(r_2, LIGHT), 0.0, 1.0), 6.0))));
return vec4(mix(skin, bead, _e3), 1.0);
}
void setup() {
float gear_1 = _group_0_binding_0.gear.x;
float _e8 = _group_0_binding_0.form.x;
float _e17 = _group_0_binding_0.form.x;
sink = ((((_e8 > 0.0) ? 0.135 : -0.3) * _e17) * (1.0 - gear_1));
vec4 _e24 = _group_0_binding_0.head;
vec4 c_5 = cos(_e24);
vec4 _e28 = _group_0_binding_0.head;
vec4 s_1 = sin(_e28);
mat3x3 yaw = mat3x3(vec3(c_5.x, 0.0, s_1.x), vec3(0.0, 1.0, 0.0), vec3(-(s_1.x), 0.0, c_5.x));
mat3x3 pitch = mat3x3(vec3(1.0, 0.0, 0.0), vec3(0.0, c_5.y, -(s_1.y)), vec3(0.0, s_1.y, c_5.y));
mat3x3 roll = mat3x3(vec3(c_5.z, -(s_1.z), 0.0), vec3(s_1.z, c_5.z, 0.0), vec3(0.0, 0.0, 1.0));
toHead = ((roll * transpose(pitch)) * yaw);
float _e79 = _group_0_binding_0.head.w;
if ((_e79 != 0.0)) {
vec3 k_3 = vec3(-0.19081, 0.98163, 0.0);
float t_3 = (1.0 - c_5.w);
mat3x3 _e129 = toHead;
toHead = (_e129 * mat3x3(vec3((((t_3 * k_3.x) * k_3.x) + c_5.w), ((t_3 * k_3.x) * k_3.y), (s_1.w * k_3.y)), vec3(((t_3 * k_3.x) * k_3.y), (((t_3 * k_3.y) * k_3.y) + c_5.w), (-(s_1.w) * k_3.x)), vec3((-(s_1.w) * k_3.y), (s_1.w * k_3.x), c_5.w)));
}
float _e133 = _group_0_binding_0.roll;
float rc = cos(_e133);
float _e137 = _group_0_binding_0.roll;
float rs = sin(_e137);
spinHead = mat3x3(vec3(rc, rs, 0.0), vec3(-(rs), rc, 0.0), vec3(0.0, 0.0, 1.0));
mat3x3 _e152 = spinHead;
mat3x3 _e153 = toHead;
toHead = (_e153 * _e152);
float _e159 = _group_0_binding_0.body.x;
float _e163 = _group_0_binding_0.body.y;
float _e175 = _group_0_binding_0.form.x;
float _e184 = _group_0_binding_0.form.x;
scale = (((min(_e159, _e163) * 0.6) * (1.0 - (0.22 * gear_1))) * ((1.0 - (0.3 * clamp(_e175, 0.0, 1.0))) - (0.45 * clamp(-(_e184), 0.0, 1.0))));
return;
}
Ray camera() {
vec2 _e1 = coord;
vec2 _e6 = _group_0_binding_0.size;
float _e11 = _group_0_binding_0.size.y;
vec2 uv = (((_e1 * 2.0) - _e6) / vec2(_e11));
float _e18 = _group_0_binding_0.form.y;
float _e22 = _group_0_binding_0.size.y;
pixel = (16.83 / (_e18 * _e22));
vec3 origin = vec3(0.0, 0.5, 8.5);
vec3 f_2 = normalize((vec3(0.0, -0.02, 0.0) - origin));
vec3 r_3 = normalize(cross(f_2, vec3(0.0, 1.0, 0.0)));
float _e45 = _group_0_binding_0.form.y;
return Ray(origin, normalize((((f_2 * _e45) + (uv.x * r_3)) + (uv.y * cross(r_3, f_2)))));
}
float ground(Ray ray) {
float t_4 = ((-1.02 - ray.origin.y) / ray.dir.y);
if ((t_4 < 0.0)) {
return 0.0;
}
vec3 g_1 = (ray.origin + (ray.dir * t_4));
float _e18 = _group_0_binding_0.body.z;
float h_5 = max(_e18, 0.0);
float _e25 = _group_0_binding_0.body.x;
vec2 e_2 = (g_1.xz / vec2((_e25 * (0.95 + (h_5 * 0.3))), (0.8 + (h_5 * 0.3))));
return ((exp((-(dot(e_2, e_2)) * 2.4)) * 0.3) / (1.0 + (h_5 * 2.2)));
}
float leave(Ray ray_1) {
float h_6 = _group_0_binding_0.body.y;
float _e8 = _group_0_binding_0.wob.x;
float b_7 = (((0.16 * _e8) * h_6) * h_6);
float _e16 = _group_0_binding_0.body.w;
mat2x2 _e17 = rot(_e16);
float _e19 = sink;
vec2 c_6 = (_e17 * vec2(b_7, (h_6 * (1.0 - _e19))));
float _e32 = _group_0_binding_0.body.z;
vec3 k_4 = (vec3(c_6.x, ((c_6.y - 1.0) + _e32), 0.0) - ray_1.origin);
float _e40 = _group_0_binding_0.reach;
float _e44 = _group_0_binding_0.body.x;
float _e52 = pixel;
float r_4 = (((_e40 * max(_e44, h_6)) + (4.0 * abs(b_7))) + (_e52 * 4.0));
float m_1 = dot(k_4, ray_1.dir);
float d_3 = (((r_4 * r_4) - dot(k_4, k_4)) + (m_1 * m_1));
return ((d_3 < 0.0) ? -1.0 : (m_1 + sqrt(max(d_3, 0.0))));
}
vec3 toBody(vec3 at) {
vec3 p = vec3(0.0);
p = at;
float _e6 = _group_0_binding_0.body.z;
float _e9 = p.y;
p.y = (_e9 + (1.0 - _e6));
float _e14 = _group_0_binding_0.body.w;
mat2x2 _e16 = rot(-(_e14));
vec3 _e17 = p;
vec2 leaned = (_e16 * _e17.xy);
float _e24 = _group_0_binding_0.wob.x;
float _e34 = p.z;
p = vec3((leaned.x - (((_e24 * leaned.y) * leaned.y) * 0.16)), leaned.y, _e34);
vec3 _e36 = p;
vec4 _e39 = _group_0_binding_0.body;
p = (_e36 / _e39.xyx);
float _e44 = sink;
float _e47 = p.y;
p.y = (_e47 - (1.0 - _e44));
vec3 _e49 = p;
return _e49;
}
float map(vec3 p_1) {
vec3 _e1 = toBody(p_1);
mat3x3 _e3 = toHead;
float _e5 = form((_e3 * _e1), _e1);
float _e7 = scale;
return (_e5 * _e7);
}
Trace trace(Ray ray_2) {
float t = 6.6;
float nearest = 1000.0;
float at_1 = 0.0;
int i = 0;
float _e1 = leave(ray_2);
float end = min(_e1, 10.8);
float _e8 = t;
at_1 = _e8;
bool loop_init = true;
while(true) {
if (!loop_init) {
int _e35 = i;
i = (_e35 + 1);
}
loop_init = false;
int _e12 = i;
float _e15 = t;
if (((_e12 < 72) && (_e15 <= end))) {
} else {
break;
}
{
float _e20 = t;
float _e23 = map((ray_2.origin + (ray_2.dir * _e20)));
float _e24 = nearest;
if ((_e23 < _e24)) {
nearest = _e23;
float _e26 = t;
at_1 = _e26;
}
if ((_e23 < 0.0016)) {
float _e29 = t;
return Trace(_e29, 1.0);
}
float _e32 = t;
t = (_e32 + _e23);
}
}
float _e37 = at_1;
float _e39 = pixel;
float _e42 = nearest;
return Trace(_e37, (1.0 - smoothstep(0.0, (_e39 * 1.3), _e42)));
}
vec3 normal(vec3 p_2) {
vec2 e_3 = vec2(0.004, -0.004);
float _e7 = map((p_2 + e_3.xyy));
float _e12 = map((p_2 + e_3.yyx));
float _e18 = map((p_2 + e_3.yxy));
float _e24 = map((p_2 + e_3.xxx));
return normalize(((((e_3.xyy * _e7) + (e_3.yyx * _e12)) + (e_3.yxy * _e18)) + (e_3.xxx * _e24)));
}
Hit surface(vec3 p_3, vec3 dir) {
vec3 _e2 = normal(p_3);
vec3 _e3 = toBody(p_3);
mat3x3 _e5 = toHead;
vec3 q_5 = (_e5 * _e3);
float _e7 = boxy(q_5);
float _e11 = map((p_3 + (_e2 * 0.16)));
float _e13 = scale;
float _e22 = map((p_3 + (_e2 * 0.4)));
float _e24 = scale;
float ao = clamp((((_e11 / (0.16 * _e13)) * 0.6) + ((_e22 / (0.4 * _e24)) * 0.4)), 0.0, 1.0);
mat3x3 _e35 = toHead;
return Hit(p_3, (q_5 * _e7), (_e3 * _e7), _e2, (_e35 * _e2), dir, ao);
}
vec4 moonlit(vec4 c, Hit h_2) {
float lum = dot(c.xyz, vec3(0.3, 0.59, 0.11));
float rim = ((pow((1.0 - clamp(dot(h_2.n, -(h_2.dir)), 0.0, 1.0)), 2.4) * smoothstep(0.8, 0.25, lum)) * smoothstep(0.0, 0.15, (c.z - c.x)));
return vec4(mix(c.xyz, vec3(0.6, 0.79, 1.0), ((rim * 0.85) * c.w)), c.w);
}
vec4 paint() {
vec4 c_1 = vec4(0.0);
Ray _e0 = camera();
float _e1 = ground(_e0);
float shadow = (_e1 * 1.0);
vec4 floor_ = vec4((vec3(0.05, 0.1, 0.3) * shadow), shadow);
Trace _e10 = trace(_e0);
if ((_e10.cover <= 0.0)) {
return floor_;
}
Hit _e20 = surface((_e0.origin + (_e0.dir * _e10.at)), _e0.dir);
vec4 _e21 = shade(_e20);
c_1 = _e21;
float _e27 = _group_0_binding_0.fx.z;
if ((MOONLIT && (_e27 > 0.5))) {
vec4 _e31 = c_1;
vec4 _e32 = moonlit(_e31, _e20);
c_1 = _e32;
}
float _e34 = c_1.w;
float a_7 = (_e34 * _e10.cover);
vec4 _e37 = c_1;
return (vec4((_e37.xyz * a_7), a_7) + (floor_ * (1.0 - a_7)));
}
vec3 gamut(float l, vec2 ab) {
vec3 g = vec3(0.0);
g = vec3(((l + (0.3963 * ab.x)) + (0.2158 * ab.y)), ((l - (0.1056 * ab.x)) - (0.0639 * ab.y)), ((l - (0.0895 * ab.x)) - (1.2915 * ab.y)));
vec3 _e28 = g;
vec3 _e29 = g;
vec3 _e31 = g;
g = ((_e28 * _e29) * _e31);
vec3 _e33 = g;
vec3 _e39 = g;
vec3 _e45 = g;
return vec3(dot(_e33, vec3(4.0767, -3.3077, 0.231)), dot(_e39, vec3(-1.2684, 2.6098, -0.3413)), dot(_e45, vec3(-0.0042, -0.7034, 1.7076)));
}
bool fits(vec3 u) {
return ((min(u.x, min(u.y, u.z)) > -0.004) && (max(u.x, max(u.y, u.z)) < 1.004));
}
vec3 tinted(vec3 c_2) {
float l_1 = 0.0;
vec3 u_1 = vec3(0.0);
float lo = 0.0;
float hi = 1.0;
int i_1 = 0;
vec3 k_5 = pow(clamp(c_2, vec3(0.0), vec3(1.0)), vec3(2.2));
vec3 m_2 = pow(vec3(dot(k_5, vec3(0.4122, 0.5363, 0.0515)), dot(k_5, vec3(0.2119, 0.6807, 0.1074)), dot(k_5, vec3(0.0883, 0.2817, 0.63))), vec3(0.33333334));
l_1 = dot(m_2, vec3(0.2105, 0.7936, -0.0041));
vec2 ab_1 = vec2(dot(m_2, vec3(1.978, -2.4286, 0.4506)), dot(m_2, vec3(0.0259, 0.7828, -0.8087)));
float w_1 = smoothstep(0.015, -0.03, ab_1.y);
float _e48 = _group_0_binding_0.tint.x;
float _e52 = _group_0_binding_0.tint.w;
float _e53 = l_1;
mat2x2 _e60 = rot((_e48 - (_e52 * max(0.0, (0.62 - _e53)))));
float _e66 = _group_0_binding_0.tint.y;
vec2 turned = ((transpose(_e60) * ab_1) * _e66);
float _e68 = l_1;
float _e69 = l_1;
float _e75 = _group_0_binding_0.tint.z;
float _e77 = l_1;
l_1 = mix(_e68, pow(max(_e69, 0.001), _e75), smoothstep(0.15, 0.5, _e77));
float _e82 = l_1;
vec3 _e83 = gamut(_e82, turned);
u_1 = _e83;
vec3 _e85 = u_1;
bool _e86 = fits(_e85);
if (!(_e86)) {
bool loop_init_1 = true;
while(true) {
if (!loop_init_1) {
int _e107 = i_1;
i_1 = (_e107 + 1);
}
loop_init_1 = false;
int _e94 = i_1;
if ((_e94 < 9)) {
} else {
break;
}
{
float _e97 = lo;
float _e98 = hi;
float mid = ((_e97 + _e98) * 0.5);
float _e102 = l_1;
vec3 _e104 = gamut(_e102, (turned * mid));
bool _e105 = fits(_e104);
if (_e105) {
lo = mid;
} else {
hi = mid;
}
}
}
float _e109 = l_1;
float _e110 = lo;
vec3 _e112 = gamut(_e109, (turned * _e110));
u_1 = _e112;
}
vec3 _e113 = u_1;
return mix(c_2, pow(clamp(_e113, vec3(0.0), vec3(1.0)), vec3(0.45454547)), w_1);
}
vec4 painted(vec4 position_1) {
vec2 _e4 = _group_0_binding_0.origin;
vec2 at_3 = (position_1.xy - _e4);
float _e11 = _group_0_binding_0.size.y;
coord = vec2(at_3.x, (_e11 - at_3.y));
setup();
vec4 _e15 = paint();
float _e19 = _group_0_binding_0.tint.x;
float _e25 = _group_0_binding_0.tint.y;
if ((((_e19 == 0.0) && (_e25 == 1.0)) || (_e15.w <= 0.002))) {
return _e15;
}
vec3 _e37 = tinted((_e15.xyz / vec3(_e15.w)));
return vec4((_e37 * _e15.w), _e15.w);
}
float hash(vec3 v) {
vec3 p_5 = (fract(((v * 0.3183099) + vec3(0.1))) * 17.0);
return fract((((p_5.x * p_5.y) * p_5.z) * ((p_5.x + p_5.y) + p_5.z)));
}
float noise(vec3 x) {
vec3 f = vec3(0.0);
vec3 i_2 = floor(x);
f = fract(x);
vec3 _e4 = f;
vec3 _e5 = f;
vec3 _e7 = f;
f = ((_e4 * _e5) * (vec3(3.0) - (2.0 * _e7)));
vec3 a_8 = (fract(((i_2 * 0.3183099) + vec3(0.1))) * 17.0);
vec3 b_8 = (fract((((i_2 + vec3(1.0)) * 0.3183099) + vec3(0.1))) * 17.0);
vec4 X = vec4(a_8.x, b_8.x, a_8.x, b_8.x);
vec4 Y = vec4(a_8.y, a_8.y, b_8.y, b_8.y);
vec4 P = (X * Y);
vec4 S = (X + Y);
vec4 g_2 = fract(((P * a_8.z) * (S + vec4(a_8.z))));
vec4 h_7 = fract(((P * b_8.z) * (S + vec4(b_8.z))));
float _e66 = f.x;
vec4 m_3 = mix(vec4(g_2.xz, h_7.xz), vec4(g_2.yw, h_7.yw), _e66);
float _e71 = f.y;
vec2 k_6 = mix(m_3.xz, m_3.yw, _e71);
float _e76 = f.z;
return mix(k_6.x, k_6.y, _e76);
}
vec3 noise3_(vec3 x_1, vec2 gap) {
float _e2 = noise(x_1);
float _e6 = noise((x_1 + vec3(gap.x)));
float _e10 = noise((x_1 + vec3(gap.y)));
return vec3(_e2, _e6, _e10);
}
float fbm(vec3 p_4) {
float _e1 = noise(p_4);
float _e9 = noise(((p_4 * 2.03) + vec3(7.0)));
float _e18 = noise(((p_4 * 4.1) + vec3(3.0)));
return (((_e1 * 0.55) + (_e9 * 0.28)) + (_e18 * 0.17));
}
float smax(float a_4, float b_5, float k_1) {
float _e5 = smin(-(a_4), -(b_5), k_1);
return -(_e5);
}
vec3 ramp(vec3 a_5, vec3 b_6, vec3 c_3, vec3 d_1, float at_2) {
float t_5 = (clamp(at_2, 0.0, 1.0) * 3.0);
if ((t_5 < 1.0)) {
return mix(a_5, b_6, t_5);
}
if ((t_5 < 2.0)) {
return mix(b_6, c_3, (t_5 - 1.0));
}
return mix(c_3, d_1, (t_5 - 2.0));
}
float window(vec3 r) {
float pane = ((smoothstep(0.56, 0.7, r.y) * smoothstep(0.97, 0.88, r.y)) * smoothstep(0.52, 0.36, abs((r.x + 0.34))));
float lamp = smoothstep(0.95, 0.98, dot(r, vec3(0.7644708, 0.20385888, 0.6115766)));
return (((pane * 0.85) + (0.4 * lamp)) + (0.14 * smoothstep(-0.2, 1.0, r.y)));
}
float inked(float e_1) {
return (1.0 - smoothstep(-0.006, 0.01, e_1));
}
float cubed() {
float _e3 = _group_0_binding_0.form.x;
float _e8 = _group_0_binding_0.gear.x;
return (clamp(_e3, 0.0, 1.0) * (1.0 - _e8));
}
void main() {
vec4 position = gl_FragCoord;
depth = 1.0;
vec4 _e3 = painted(position);
float _e5 = depth;
Fur _tmp_return = Fur(_e3, _e5);
_fs2p_location0 = _tmp_return.color;
gl_FragDepth = _tmp_return.depth;
return;
}`}});var o_={};H(o_,{default:()=>zt});var zt,a_=T(()=>{zt={fragment:`#version 300 es
precision highp float;
precision highp int;
struct Strand {
float height;
float twist;
float id;
};
struct Orb {
vec4 head;
vec4 body;
vec4 fx;
vec4 eye;
vec4 look;
vec4 tint;
vec3 wob;
float reach;
vec3 motion;
float roll;
vec2 gear;
vec2 brow;
vec2 form;
vec2 size;
vec4 pupils;
vec3 cloth;
float time;
float seed;
float slack;
vec2 origin;
};
struct Hit {
vec3 p;
vec3 q;
vec3 b;
vec3 n;
vec3 nq;
vec3 dir;
float ao;
};
struct Ray {
vec3 origin;
vec3 dir;
};
struct Trace {
float at;
float cover;
};
const vec4 SHADOW = vec4(0.05, 0.1, 0.3, 1.0);
const bool MOONLIT = true;
const vec3 WINDS[3] = vec3[3](vec3(0.23809524, 0.95238096, 0.1904762), vec3(0.90815324, 0.31785363, -0.27244598), vec3(-0.42107597, 0.33686078, 0.84215194));
const vec3 LIGHT = vec3(-0.42333376, 0.7196674, 0.55033386);
const vec3 NAVY = vec3(0.03, 0.075, 0.25);
layout(std140) uniform OrbBlock { Orb _group_0_binding_0; };
mat3x3 toHead = mat3x3(0.0);
mat3x3 spinHead = mat3x3(0.0);
float scale = 0.0;
float pixel = 0.0;
float sink = 0.0;
vec2 coord = vec2(0.0);
layout(location = 0) out vec4 _fs2p_location0;
float grow(vec3 b) {
float _e4 = _group_0_binding_0.gear.x;
return smoothstep(0.0, 1.0, (((_e4 * 2.3) - 0.15) - ((0.5 - (0.5 * b.y)) + (0.12 * sin((atan(b.y, b.x) + (b.z * 3.0)))))));
}
float noise(vec3 x) {
vec3 f = vec3(0.0);
vec3 i_3 = floor(x);
f = fract(x);
vec3 _e4 = f;
vec3 _e5 = f;
vec3 _e7 = f;
f = ((_e4 * _e5) * (vec3(3.0) - (2.0 * _e7)));
vec3 a_6 = (fract(((i_3 * 0.3183099) + vec3(0.1))) * 17.0);
vec3 b_7 = (fract((((i_3 + vec3(1.0)) * 0.3183099) + vec3(0.1))) * 17.0);
vec4 X = vec4(a_6.x, b_7.x, a_6.x, b_7.x);
vec4 Y = vec4(a_6.y, a_6.y, b_7.y, b_7.y);
vec4 P = (X * Y);
vec4 S = (X + Y);
vec4 g_1 = fract(((P * a_6.z) * (S + vec4(a_6.z))));
vec4 h_3 = fract(((P * b_7.z) * (S + vec4(b_7.z))));
float _e66 = f.x;
vec4 m = mix(vec4(g_1.xz, h_3.xz), vec4(g_1.yw, h_3.yw), _e66);
float _e71 = f.y;
vec2 k_2 = mix(m.xz, m.yw, _e71);
float _e76 = f.z;
return mix(k_2.x, k_2.y, _e76);
}
Strand strand(vec3 n) {
Strand top = Strand(-1.0, 0.0, 0.0);
int i = 0;
bool loop_init = true;
while(true) {
if (!loop_init) {
int _e91 = i;
i = (_e91 + 1);
}
loop_init = false;
int _e8 = i;
if ((_e8 < 3)) {
} else {
break;
}
{
int _e12 = i;
vec3 axis = WINDS[_e12];
int _e14 = i;
float turn = float(_e14);
float lat = asin(clamp(dot(n, axis), -1.0, 1.0));
float _e29 = noise(((n * 1.5) + vec3((turn * 9.0))));
float row = ((lat * 7.0) + (_e29 * 0.6));
float across = (fract(row) - 0.5);
float _e57 = noise((((n * 1.45) + vec3((turn * 17.0))) + vec3((floor(row) * 0.21))));
float height = ((sqrt(max(0.0, (1.0 - ((across * across) * 4.4)))) * 0.5) + _e57);
float _e60 = top.height;
if ((height > _e60)) {
vec3 u_2 = normalize(cross(axis, vec3(0.3, 0.2, 0.9)));
float angle = atan(dot(n, cross(axis, u_2)), dot(n, u_2));
float _e82 = _group_0_binding_0.motion.y;
top = Strand(height, sin(((((angle * 34.0) * cos(lat)) + (across * 9.0)) - _e82)), (turn + (floor(row) * 0.37)));
}
}
}
Strand _e93 = top;
return _e93;
}
mat2x2 rot(float a) {
float c_4 = cos(a);
float s = sin(a);
return mat2x2(vec2(c_4, -(s)), vec2(s, c_4));
}
float eye(vec3 n_1, float side, vec2 look, float brow) {
vec2 e = vec2(0.0);
float w = 0.0;
float h = 0.0;
float _e7 = _group_0_binding_0.eye.z;
float a_7 = (side * _e7);
vec3 f_1 = normalize(vec3(sin(a_7), 0.05, cos(a_7)));
if ((dot(n_1, f_1) < 0.15)) {
return 9.0;
}
vec3 r_1 = normalize(cross(vec3(0.0, 1.0, 0.0), f_1));
mat2x2 _e24 = rot(brow);
e = (_e24 * vec2(dot(n_1, r_1), dot(n_1, cross(f_1, r_1))));
float _e34 = _group_0_binding_0.eye.x;
float _e40 = _group_0_binding_0.fx.x;
w = ((_e34 * look.x) * mix(1.14, 1.0, clamp(_e40, 0.0, 1.0)));
float _e50 = _group_0_binding_0.eye.y;
float _e56 = _group_0_binding_0.fx.x;
h = max(((_e50 * look.y) * _e56), 0.02);
float _e61 = h;
float _e62 = w;
if ((_e61 < _e62)) {
vec2 _e64 = e;
e = _e64.yx;
float t_1 = w;
float _e67 = h;
w = _e67;
h = t_1;
}
float _e70 = e.y;
float _e71 = w;
float _e72 = h;
float _e74 = h;
float _e75 = w;
float _e78 = e.y;
e.y = (_e78 - clamp(_e70, (_e71 - _e72), (_e74 - _e75)));
vec2 _e80 = e;
float _e82 = w;
return (length(_e80) - _e82);
}
float eyes(vec3 n_2) {
float _e4 = _group_0_binding_0.eye.x;
if ((_e4 < 0.004)) {
return 9.0;
}
vec4 _e11 = _group_0_binding_0.look;
float _e16 = _group_0_binding_0.brow.x;
float _e17 = eye(n_2, -1.0, _e11.xy, _e16);
vec4 _e21 = _group_0_binding_0.look;
float _e26 = _group_0_binding_0.brow.y;
float _e27 = eye(n_2, 1.0, _e21.zw, _e26);
return min(_e17, _e27);
}
float shape(vec3 q, vec3 b_1) {
vec3 n_3 = normalize(q);
Strand _e3 = strand(n_3);
float _e4 = eyes(n_3);
float calm = smoothstep(0.01, 0.1, _e4);
float _e12 = _group_0_binding_0.motion.x;
return (length(q) - (0.86 + mix(0.11, (((0.13 + (0.05 * _e12)) * _e3.height) + (0.012 * _e3.twist)), calm)));
}
float hash(vec3 v) {
vec3 p_5 = (fract(((v * 0.3183099) + vec3(0.1))) * 17.0);
return fract((((p_5.x * p_5.y) * p_5.z) * ((p_5.x + p_5.y) + p_5.z)));
}
vec3 ramp(vec3 a_1, vec3 b_2, vec3 c, vec3 d, float at) {
float t_2 = (clamp(at, 0.0, 1.0) * 3.0);
if ((t_2 < 1.0)) {
return mix(a_1, b_2, t_2);
}
if ((t_2 < 2.0)) {
return mix(b_2, c, (t_2 - 1.0));
}
return mix(c, d, (t_2 - 2.0));
}
vec4 shade(Hit h_1) {
vec3 col = vec3(0.0);
vec3 m_1 = normalize(h_1.q);
Strand _e3 = strand(m_1);
float _e11 = hash(vec3(floor((_e3.id * 10.0)), 2.0, 3.0));
float lit = clamp(((dot(h_1.n, LIGHT) + 0.45) / 1.45), 0.0, 1.0);
float _e40 = _group_0_binding_0.time;
vec3 _e51 = ramp(vec3(0.42, 0.64, 0.98), vec3(0.55, 0.75, 1.0), vec3(0.72, 0.86, 1.0), vec3(0.9, 0.95, 1.0), ((_e11 * 0.85) + (0.12 * sin(((_e40 * 0.8) + (m_1.y * 3.0))))));
col = _e51;
vec3 _e53 = col;
float _e63 = _group_0_binding_0.fx.y;
col = mix(_e53, vec3(1.0, 0.68, 0.55), (step(0.9, _e11) * (0.65 + (0.35 * _e63))));
vec3 _e85 = col;
col = (_e85 * (mix(vec3(0.56, 0.63, 0.9), vec3(1.1, 1.08, 1.05), lit) * (0.9 + (0.12 * _e3.twist))));
vec3 _e101 = col;
col = (_e101 * (mix(0.68, 1.04, clamp(((_e3.height - 0.45) * 1.6), 0.0, 1.0)) * mix(0.72, 1.0, h_1.ao)));
float _e103 = eyes(m_1);
vec3 _e104 = col;
col = mix(_e104, vec3(0.8, 0.9, 1.0), (0.35 * smoothstep(0.15, 0.01, _e103)));
vec3 _e126 = col;
col = (_e126 + vec3((pow((1.0 - clamp(dot(-(h_1.dir), h_1.n), 0.0, 1.0)), 3.0) * 0.16)));
vec3 _e129 = col;
return vec4(mix(_e129, (NAVY + vec3((0.04 * lit))), (1.0 - smoothstep(-0.004, 0.014, _e103))), 1.0);
}
vec3 noise3_(vec3 x_1, vec2 gap) {
float _e2 = noise(x_1);
float _e6 = noise((x_1 + vec3(gap.x)));
float _e10 = noise((x_1 + vec3(gap.y)));
return vec3(_e2, _e6, _e10);
}
float fbm(vec3 p) {
float _e1 = noise(p);
float _e9 = noise(((p * 2.03) + vec3(7.0)));
float _e18 = noise(((p * 4.1) + vec3(3.0)));
return (((_e1 * 0.55) + (_e9 * 0.28)) + (_e18 * 0.17));
}
float smin(float a_2, float b_3, float k) {
float h_4 = (max((k - abs((a_2 - b_3))), 0.0) / k);
return (min(a_2, b_3) - (((h_4 * h_4) * k) * 0.25));
}
float cogs(vec3 b_4) {
float a_3 = 0.0;
float l_2 = length(b_4.xy);
float _e9 = _group_0_binding_0.gear.y;
a_3 = ((atan(b_4.y, b_4.x) + _e9) + 0.5236);
float _e14 = a_3;
float _e15 = a_3;
a_3 = ((_e14 - (1.0472 * floor((_e15 / 1.0472)))) - 0.5236);
float _e24 = a_3;
float _e26 = a_3;
vec2 v_1 = (l_2 * vec2(cos(_e24), abs(sin(_e26))));
vec2 k_3 = vec2((abs((v_1.x - 0.8)) - 0.18), ((v_1.y - 0.215) + (0.16 * (v_1.x - 0.8))));
float t_3 = ((length(max(k_3, vec2(0.0))) + min(max(k_3.x, k_3.y), 0.0)) - 0.045);
float _e62 = smin((l_2 - 0.76), t_3, 0.07);
float z = (length(vec3(b_4.xy, (abs(b_4.z) + 0.38))) - 1.24);
float h_5 = (max((0.16 - abs((_e62 - z))), 0.0) / 0.16);
return (max(_e62, z) + ((h_5 * h_5) * 0.04));
}
vec3 toBody(vec3 at_1) {
vec3 p_1 = vec3(0.0);
p_1 = at_1;
float _e6 = _group_0_binding_0.body.z;
float _e9 = p_1.y;
p_1.y = (_e9 + (1.0 - _e6));
float _e14 = _group_0_binding_0.body.w;
mat2x2 _e16 = rot(-(_e14));
vec3 _e17 = p_1;
vec2 leaned = (_e16 * _e17.xy);
float _e24 = _group_0_binding_0.wob.x;
float _e34 = p_1.z;
p_1 = vec3((leaned.x - (((_e24 * leaned.y) * leaned.y) * 0.16)), leaned.y, _e34);
vec3 _e36 = p_1;
vec4 _e39 = _group_0_binding_0.body;
p_1 = (_e36 / _e39.xyx);
float _e44 = sink;
float _e47 = p_1.y;
p_1.y = (_e47 - (1.0 - _e44));
vec3 _e49 = p_1;
return _e49;
}
float smax(float a_4, float b_5, float k_1) {
float _e5 = smin(-(a_4), -(b_5), k_1);
return -(_e5);
}
float window(vec3 r) {
float pane = ((smoothstep(0.56, 0.7, r.y) * smoothstep(0.97, 0.88, r.y)) * smoothstep(0.52, 0.36, abs((r.x + 0.34))));
float lamp = smoothstep(0.95, 0.98, dot(r, vec3(0.7644708, 0.20385888, 0.6115766)));
return (((pane * 0.85) + (0.4 * lamp)) + (0.14 * smoothstep(-0.2, 1.0, r.y)));
}
float inked(float e_1) {
return (1.0 - smoothstep(-0.006, 0.01, e_1));
}
float cubed() {
float _e3 = _group_0_binding_0.form.x;
float _e8 = _group_0_binding_0.gear.x;
return (clamp(_e3, 0.0, 1.0) * (1.0 - _e8));
}
float peak(vec3 q_1) {
vec4 d_1 = vec4(0.0);
d_1 = max(vec4(((0.8 * abs(q_1.x)) + (0.45 * q_1.y)), ((0.8 * abs(q_1.z)) + (0.45 * q_1.y)), (-0.8 * q_1.y), (0.52 * q_1.y)), vec4(0.0001));
vec4 _e28 = d_1;
vec4 _e29 = d_1;
d_1 = (_e29 * _e28);
vec4 _e31 = d_1;
vec4 _e32 = d_1;
d_1 = (_e32 * _e31);
vec4 _e34 = d_1;
vec4 _e35 = d_1;
d_1 = (_e35 * _e34);
float _e38 = d_1.x;
float _e40 = d_1.y;
float _e43 = d_1.z;
float _e46 = d_1.w;
return (pow((((_e38 + _e40) + _e43) + _e46), 0.125) / ((0.565 * length(q_1)) + 0.0001));
}
float boxy(vec3 q_2) {
vec3 a_5 = vec3(0.0);
float form_1 = _group_0_binding_0.form.x;
if ((abs(form_1) < 0.001)) {
return 1.0;
}
if ((form_1 < 0.0)) {
float _e11 = peak(q_2);
float _e16 = _group_0_binding_0.gear.x;
return mix(1.0, _e11, (-(form_1) * (1.0 - _e16)));
}
a_5 = (abs(q_2) + vec3(0.0001));
float _e28 = a_5.x;
float _e30 = a_5.y;
float _e32 = a_5.z;
float m_2 = max(_e28, max(_e30, _e32));
vec3 _e35 = a_5;
a_5 = (_e35 / vec3(m_2));
vec3 _e38 = a_5;
vec3 _e39 = a_5;
vec3 _e41 = a_5;
a_5 = (_e41 * (_e38 * _e39));
vec3 _e43 = a_5;
vec3 _e44 = a_5;
a_5 = (_e44 * _e43);
float _e47 = a_5.x;
float _e49 = a_5.y;
float _e52 = a_5.z;
float l_3 = (m_2 * pow(((_e47 + _e49) + _e52), 0.16667));
float _e66 = _group_0_binding_0.gear.x;
return mix(1.0, (l_3 / ((0.865 * length(q_2)) + 0.0001)), (form_1 * (1.0 - _e66)));
}
void setup() {
float gear = _group_0_binding_0.gear.x;
float _e8 = _group_0_binding_0.form.x;
float _e17 = _group_0_binding_0.form.x;
sink = ((((_e8 > 0.0) ? 0.135 : -0.3) * _e17) * (1.0 - gear));
vec4 _e24 = _group_0_binding_0.head;
vec4 c_5 = cos(_e24);
vec4 _e28 = _group_0_binding_0.head;
vec4 s_1 = sin(_e28);
mat3x3 yaw = mat3x3(vec3(c_5.x, 0.0, s_1.x), vec3(0.0, 1.0, 0.0), vec3(-(s_1.x), 0.0, c_5.x));
mat3x3 pitch = mat3x3(vec3(1.0, 0.0, 0.0), vec3(0.0, c_5.y, -(s_1.y)), vec3(0.0, s_1.y, c_5.y));
mat3x3 roll = mat3x3(vec3(c_5.z, -(s_1.z), 0.0), vec3(s_1.z, c_5.z, 0.0), vec3(0.0, 0.0, 1.0));
toHead = ((roll * transpose(pitch)) * yaw);
float _e79 = _group_0_binding_0.head.w;
if ((_e79 != 0.0)) {
vec3 k_4 = vec3(-0.19081, 0.98163, 0.0);
float t_4 = (1.0 - c_5.w);
mat3x3 _e129 = toHead;
toHead = (_e129 * mat3x3(vec3((((t_4 * k_4.x) * k_4.x) + c_5.w), ((t_4 * k_4.x) * k_4.y), (s_1.w * k_4.y)), vec3(((t_4 * k_4.x) * k_4.y), (((t_4 * k_4.y) * k_4.y) + c_5.w), (-(s_1.w) * k_4.x)), vec3((-(s_1.w) * k_4.y), (s_1.w * k_4.x), c_5.w)));
}
float _e133 = _group_0_binding_0.roll;
float rc = cos(_e133);
float _e137 = _group_0_binding_0.roll;
float rs = sin(_e137);
spinHead = mat3x3(vec3(rc, rs, 0.0), vec3(-(rs), rc, 0.0), vec3(0.0, 0.0, 1.0));
mat3x3 _e152 = spinHead;
mat3x3 _e153 = toHead;
toHead = (_e153 * _e152);
float _e159 = _group_0_binding_0.body.x;
float _e163 = _group_0_binding_0.body.y;
float _e175 = _group_0_binding_0.form.x;
float _e184 = _group_0_binding_0.form.x;
scale = (((min(_e159, _e163) * 0.55) * (1.0 - (0.22 * gear))) * ((1.0 - (0.3 * clamp(_e175, 0.0, 1.0))) - (0.45 * clamp(-(_e184), 0.0, 1.0))));
return;
}
Ray camera() {
vec2 _e1 = coord;
vec2 _e6 = _group_0_binding_0.size;
float _e11 = _group_0_binding_0.size.y;
vec2 uv = (((_e1 * 2.0) - _e6) / vec2(_e11));
float _e18 = _group_0_binding_0.form.y;
float _e22 = _group_0_binding_0.size.y;
pixel = (16.83 / (_e18 * _e22));
vec3 origin = vec3(0.0, 0.5, 8.5);
vec3 f_2 = normalize((vec3(0.0, -0.02, 0.0) - origin));
vec3 r_2 = normalize(cross(f_2, vec3(0.0, 1.0, 0.0)));
float _e45 = _group_0_binding_0.form.y;
return Ray(origin, normalize((((f_2 * _e45) + (uv.x * r_2)) + (uv.y * cross(r_2, f_2)))));
}
float leave(Ray ray) {
float h_6 = _group_0_binding_0.body.y;
float _e8 = _group_0_binding_0.wob.x;
float b_8 = (((0.16 * _e8) * h_6) * h_6);
float _e16 = _group_0_binding_0.body.w;
mat2x2 _e17 = rot(_e16);
float _e19 = sink;
vec2 c_6 = (_e17 * vec2(b_8, (h_6 * (1.0 - _e19))));
float _e32 = _group_0_binding_0.body.z;
vec3 k_5 = (vec3(c_6.x, ((c_6.y - 1.0) + _e32), 0.0) - ray.origin);
float _e40 = _group_0_binding_0.reach;
float _e44 = _group_0_binding_0.body.x;
float _e52 = pixel;
float r_3 = (((_e40 * max(_e44, h_6)) + (4.0 * abs(b_8))) + (_e52 * 4.0));
float m_3 = dot(k_5, ray.dir);
float d_2 = (((r_3 * r_3) - dot(k_5, k_5)) + (m_3 * m_3));
return ((d_2 < 0.0) ? -1.0 : (m_3 + sqrt(max(d_2, 0.0))));
}
float ground(Ray ray_1) {
float t_5 = ((-1.02 - ray_1.origin.y) / ray_1.dir.y);
if ((t_5 < 0.0)) {
return 0.0;
}
vec3 g_2 = (ray_1.origin + (ray_1.dir * t_5));
float _e18 = _group_0_binding_0.body.z;
float h_7 = max(_e18, 0.0);
float _e25 = _group_0_binding_0.body.x;
vec2 e_2 = (g_2.xz / vec2((_e25 * (0.95 + (h_7 * 0.3))), (0.8 + (h_7 * 0.3))));
return ((exp((-(dot(e_2, e_2)) * 2.4)) * 0.3) / (1.0 + (h_7 * 2.2)));
}
float form(vec3 q_3, vec3 b_6) {
float _e2 = boxy(q_3);
float _e5 = shape((q_3 * _e2), (b_6 * _e2));
float _e9 = _group_0_binding_0.gear.x;
if ((_e9 <= 0.001)) {
return _e5;
}
float _e12 = cogs(b_6);
float _e23 = grow(b_6);
return mix(_e5, (_e12 + (clamp(((_e5 - length(b_6)) + 1.0), -0.13, 0.26) * 0.75)), _e23);
}
float map(vec3 p_2) {
vec3 _e1 = toBody(p_2);
mat3x3 _e3 = toHead;
float _e5 = form((_e3 * _e1), _e1);
float _e7 = scale;
return (_e5 * _e7);
}
vec3 normal(vec3 p_3) {
vec2 e_3 = vec2(0.004, -0.004);
float _e7 = map((p_3 + e_3.xyy));
float _e12 = map((p_3 + e_3.yyx));
float _e18 = map((p_3 + e_3.yxy));
float _e24 = map((p_3 + e_3.xxx));
return normalize(((((e_3.xyy * _e7) + (e_3.yyx * _e12)) + (e_3.yxy * _e18)) + (e_3.xxx * _e24)));
}
Hit surface(vec3 p_4, vec3 dir) {
vec3 _e2 = normal(p_4);
vec3 _e3 = toBody(p_4);
mat3x3 _e5 = toHead;
vec3 q_4 = (_e5 * _e3);
float _e7 = boxy(q_4);
float _e11 = map((p_4 + (_e2 * 0.16)));
float _e13 = scale;
float _e22 = map((p_4 + (_e2 * 0.4)));
float _e24 = scale;
float ao = clamp((((_e11 / (0.16 * _e13)) * 0.6) + ((_e22 / (0.4 * _e24)) * 0.4)), 0.0, 1.0);
mat3x3 _e35 = toHead;
return Hit(p_4, (q_4 * _e7), (_e3 * _e7), _e2, (_e35 * _e2), dir, ao);
}
Trace trace(Ray ray_2) {
float t = 6.6;
float nearest = 1000.0;
float at_2 = 0.0;
int i_1 = 0;
float _e1 = leave(ray_2);
float end = min(_e1, 10.8);
float _e8 = t;
at_2 = _e8;
bool loop_init_1 = true;
while(true) {
if (!loop_init_1) {
int _e35 = i_1;
i_1 = (_e35 + 1);
}
loop_init_1 = false;
int _e12 = i_1;
float _e15 = t;
if (((_e12 < 72) && (_e15 <= end))) {
} else {
break;
}
{
float _e20 = t;
float _e23 = map((ray_2.origin + (ray_2.dir * _e20)));
float _e24 = nearest;
if ((_e23 < _e24)) {
nearest = _e23;
float _e26 = t;
at_2 = _e26;
}
if ((_e23 < 0.0016)) {
float _e29 = t;
return Trace(_e29, 1.0);
}
float _e32 = t;
t = (_e32 + _e23);
}
}
float _e37 = at_2;
float _e39 = pixel;
float _e42 = nearest;
return Trace(_e37, (1.0 - smoothstep(0.0, (_e39 * 1.3), _e42)));
}
vec4 moonlit(vec4 c_1, Hit h_2) {
float lum = dot(c_1.xyz, vec3(0.3, 0.59, 0.11));
float rim = ((pow((1.0 - clamp(dot(h_2.n, -(h_2.dir)), 0.0, 1.0)), 2.4) * smoothstep(0.8, 0.25, lum)) * smoothstep(0.0, 0.15, (c_1.z - c_1.x)));
return vec4(mix(c_1.xyz, vec3(0.6, 0.79, 1.0), ((rim * 0.85) * c_1.w)), c_1.w);
}
vec4 paint() {
vec4 c_2 = vec4(0.0);
Ray _e0 = camera();
float _e1 = ground(_e0);
float shadow = (_e1 * 1.0);
vec4 floor_ = vec4((vec3(0.05, 0.1, 0.3) * shadow), shadow);
Trace _e10 = trace(_e0);
if ((_e10.cover <= 0.0)) {
return floor_;
}
Hit _e20 = surface((_e0.origin + (_e0.dir * _e10.at)), _e0.dir);
vec4 _e21 = shade(_e20);
c_2 = _e21;
float _e27 = _group_0_binding_0.fx.z;
if ((MOONLIT && (_e27 > 0.5))) {
vec4 _e31 = c_2;
vec4 _e32 = moonlit(_e31, _e20);
c_2 = _e32;
}
float _e34 = c_2.w;
float a_8 = (_e34 * _e10.cover);
vec4 _e37 = c_2;
return (vec4((_e37.xyz * a_8), a_8) + (floor_ * (1.0 - a_8)));
}
vec3 gamut(float l, vec2 ab) {
vec3 g = vec3(0.0);
g = vec3(((l + (0.3963 * ab.x)) + (0.2158 * ab.y)), ((l - (0.1056 * ab.x)) - (0.0639 * ab.y)), ((l - (0.0895 * ab.x)) - (1.2915 * ab.y)));
vec3 _e28 = g;
vec3 _e29 = g;
vec3 _e31 = g;
g = ((_e28 * _e29) * _e31);
vec3 _e33 = g;
vec3 _e39 = g;
vec3 _e45 = g;
return vec3(dot(_e33, vec3(4.0767, -3.3077, 0.231)), dot(_e39, vec3(-1.2684, 2.6098, -0.3413)), dot(_e45, vec3(-0.0042, -0.7034, 1.7076)));
}
bool fits(vec3 u) {
return ((min(u.x, min(u.y, u.z)) > -0.004) && (max(u.x, max(u.y, u.z)) < 1.004));
}
vec3 tinted(vec3 c_3) {
float l_1 = 0.0;
vec3 u_1 = vec3(0.0);
float lo = 0.0;
float hi = 1.0;
int i_2 = 0;
vec3 k_6 = pow(clamp(c_3, vec3(0.0), vec3(1.0)), vec3(2.2));
vec3 m_4 = pow(vec3(dot(k_6, vec3(0.4122, 0.5363, 0.0515)), dot(k_6, vec3(0.2119, 0.6807, 0.1074)), dot(k_6, vec3(0.0883, 0.2817, 0.63))), vec3(0.33333334));
l_1 = dot(m_4, vec3(0.2105, 0.7936, -0.0041));
vec2 ab_1 = vec2(dot(m_4, vec3(1.978, -2.4286, 0.4506)), dot(m_4, vec3(0.0259, 0.7828, -0.8087)));
float w_1 = smoothstep(0.015, -0.03, ab_1.y);
float _e48 = _group_0_binding_0.tint.x;
float _e52 = _group_0_binding_0.tint.w;
float _e53 = l_1;
mat2x2 _e60 = rot((_e48 - (_e52 * max(0.0, (0.62 - _e53)))));
float _e66 = _group_0_binding_0.tint.y;
vec2 turned = ((transpose(_e60) * ab_1) * _e66);
float _e68 = l_1;
float _e69 = l_1;
float _e75 = _group_0_binding_0.tint.z;
float _e77 = l_1;
l_1 = mix(_e68, pow(max(_e69, 0.001), _e75), smoothstep(0.15, 0.5, _e77));
float _e82 = l_1;
vec3 _e83 = gamut(_e82, turned);
u_1 = _e83;
vec3 _e85 = u_1;
bool _e86 = fits(_e85);
if (!(_e86)) {
bool loop_init_2 = true;
while(true) {
if (!loop_init_2) {
int _e107 = i_2;
i_2 = (_e107 + 1);
}
loop_init_2 = false;
int _e94 = i_2;
if ((_e94 < 9)) {
} else {
break;
}
{
float _e97 = lo;
float _e98 = hi;
float mid = ((_e97 + _e98) * 0.5);
float _e102 = l_1;
vec3 _e104 = gamut(_e102, (turned * mid));
bool _e105 = fits(_e104);
if (_e105) {
lo = mid;
} else {
hi = mid;
}
}
}
float _e109 = l_1;
float _e110 = lo;
vec3 _e112 = gamut(_e109, (turned * _e110));
u_1 = _e112;
}
vec3 _e113 = u_1;
return mix(c_3, pow(clamp(_e113, vec3(0.0), vec3(1.0)), vec3(0.45454547)), w_1);
}
vec4 painted(vec4 position_1) {
vec2 _e4 = _group_0_binding_0.origin;
vec2 at_3 = (position_1.xy - _e4);
float _e11 = _group_0_binding_0.size.y;
coord = vec2(at_3.x, (_e11 - at_3.y));
setup();
vec4 _e15 = paint();
float _e19 = _group_0_binding_0.tint.x;
float _e25 = _group_0_binding_0.tint.y;
if ((((_e19 == 0.0) && (_e25 == 1.0)) || (_e15.w <= 0.002))) {
return _e15;
}
vec3 _e37 = tinted((_e15.xyz / vec3(_e15.w)));
return vec4((_e37 * _e15.w), _e15.w);
}
void main() {
vec4 position = gl_FragCoord;
vec4 _e1 = painted(position);
_fs2p_location0 = _e1;
return;
}`}});var L=.56,Te={clay:{name:"Clay",cube:!0,dot:"#6b97e6",stiffness:190,damping:17,fps:16,eye:[.115,.215,.33]},glow:{name:"Glow",cube:!0,dot:"#5b8ce6",stiffness:170,damping:14,float:.04,eye:[.11,.215,.32]},flat:{name:"Flat",cube:!0,dot:"#6f9ff6",stiffness:170,damping:14,float:.04,eye:[.115,.22,.32]},nova:{name:"Nova",cube:!0,dot:"#3f6fe6",stiffness:170,damping:14,float:.06,eye:[.105,.21,.32]},chrome:{name:"Chrome",cube:!0,dot:"#7ea9ee",stiffness:170,damping:13,float:.04,eye:[.11,.215,.32]},cloud:{name:"Cloud",cube:!1,dot:"#9fc3f8",stiffness:70,damping:8,float:.1,eye:[.12,.215,.33]},plush:{name:"Plush",cube:!0,dot:"#8fb8f6",stiffness:120,damping:9,eye:[.12,.2,.33]},jelly:{name:"Jelly",cube:!0,dot:"#5f9bf4",stiffness:80,damping:6,float:.08,eye:[.105,.2,.32]},googly:{name:"Googly",cube:!0,dot:"#4f8df0",stiffness:58,damping:3.4,give:.3,eye:[.37,1,.39]},ice:{name:"Ice",cube:!0,dot:"#8cc0f4",stiffness:300,damping:22,eye:[.115,.215,.32]},ghost:{name:"Ghost",cube:!1,dot:"#a9c6f9",stiffness:70,damping:8,float:.14,give:.09,eye:[.12,.225,.32]},bubble:{name:"Bubble",cube:!0,dot:"#a9b4f6",stiffness:80,damping:6,float:.08,eye:[.105,.2,.32]},yarn:{name:"Yarn",cube:!0,dot:"#6f9ff0",stiffness:140,damping:11,eye:[.11,.2,.33]},pixel:{name:"Pixel",cube:!0,dot:"#5888e8",stiffness:240,damping:16,fps:10,eye:[.1,.2,.32]},"pixel-flat":{name:"Pixel flat",cube:!0,dot:"#689cf6",stiffness:240,damping:18,fps:15,eye:[.1,.2,.32]},snowball:{name:"Snowball",cube:!1,dot:"#b4cdf8",stiffness:130,damping:11,frame:.44,eye:[.12,.21,.33]}},T_={round:0,cube:1,pyramid:-1};function H_(_,e){return Te[_].cube?e==="pyramid"&&_.startsWith("pixel")?0:T_[e]:0}var M=Math.PI*2,g=Math.PI/180,u=(_,e=0,n=1)=>Math.max(e,Math.min(n,_)),P=(_,e,n)=>_+(e-_)*n,V=_=>_-M*Math.round(_/M);function b(_){let e=u(_);return e*e*e*(e*(6*e-15)+10)}var ne=Math.PI/2,He=72,G=_=>_.toFixed(4),I=([_,e])=>`${G(_)} ${G(e)}`,K=(_,e,n,t)=>[_+Math.cos(n)*t,e+Math.sin(n)*t],_e=({x:_,y:e,r:n,sx:t,sy:o})=>{let a=G(n*t),i=G(n*o);return`M${I([_-n*t,e])}a${a} ${i} 0 1 0 ${G(2*n*t)} 0a${a} ${i} 0 1 0 ${G(-2*n*t)} 0Z`},Ve=(_,e)=>(_**8+e**8)**.125;function R_(_,e,n){return n>0?Ve(_,e)/.93:Ve(Math.max(.855*Math.abs(_)-.519*e,0)/.6,Math.max(e,0)/.66)}function $e(_,e){return Math.abs(e)<.01?_e(_):`M${Array.from({length:He},(t,o)=>{let a=Math.cos(o/He*M),i=-Math.sin(o/He*M),r=_.r/P(1,R_(a,i,e),Math.abs(e));return I([_.x+a*r*_.sx,_.y+i*r*_.sy])}).join("L")}Z`}var Ke=(_,e,n)=>n<_+e?Math.acos(u((_**2+n*n-e**2)/(2*_*n),-1,1)):0;function Re(_,e,n){let t=e.x-_.x,o=e.y-_.y,a=Math.hypot(t,o),i=_.r+e.r;if(a<1e-4||a>=i+n||a<=Math.abs(_.r-e.r))return"";let r=.62*(1-u((a-i)/n))**.8,c=Math.atan2(o,t),l=Math.acos(u((_.r-e.r)/a,-1,1)),s={a:Ke(_.r,e.r,a),b:Ke(e.r,_.r,a)},v=s.a+(l-s.a)*r,f=Math.PI-s.b-(Math.PI-s.b-l)*r,p=K(_.x,_.y,c+v,_.r),d=K(_.x,_.y,c-v,_.r),m=K(e.x,e.y,c+f,e.r),h=K(e.x,e.y,c-f,e.r),y=Math.min(r*2.4,Math.hypot(p[0]-m[0],p[1]-m[1])/i)*Math.min(1,a*2/i),x=([w_,k_],z_,M_)=>I(K(w_,k_,z_,M_*y)),O=`C${x(p,c+v-ne,_.r)} ${x(m,c+f+ne,e.r)} ${I(m)}`,ee=`C${x(h,c-f-ne,e.r)} ${x(d,c-v+ne,_.r)} ${I(d)}`;return`M${I(p)}${O}L${I(h)}${ee}Z`}var je=.5,oe=.78,te=3.35,Je=4.05,Ze=4.6,S_=[-1,0,1],E_={form:0,lift:0},Se={path:"",blobs:[],neck:0,ball:1,eyes:1,form:0,sx:1,sy:1};function A_(_){return _<oe?b(_/oe):_<te?1:_<Je?1-b((_-te)/(Je-te)):0}var P_=_=>b((_-oe+.12)/.3)*(1-b((_-te+.42)/.34));function O_(_,e){let n=((e-oe-(_+1)*.15)/.98%1+1)%1,t=n<.5?n/.5:0,o=n>=.5&&n<.78?(n-.5)/.28:0,a=(t?Math.sin(t*M)**2*.13:0)-Math.sin(o*Math.PI)*.17;return{height:4*t*(1-t),stretch:a}}var ae=class{constructor(e){this.small=e}small;split=0;at=0;talk=0;start=-1;landed=-9;step(e,n,t,o=E_){let a=e==="dots",i=this.split;if(a?this.start<0&&(this.start=n):this.start=-1,this.at=a?(n-this.start)%Ze:this.at+t,this.split=a?A_(this.at):Math.max(0,i-t/.42),this.talk=a?P_(this.at):Math.max(0,this.talk-t/.16),i>0&&this.split===0&&(this.landed=n),this.split===0)return this.whole(n,a?this.at:Ze);let r=a?Math.abs(this.split-i)/Math.max(t,.004):2;return this.divided(r,o)}whole(e,n){let t=e-this.landed,o=t<.6?Math.sin(t*M*2.4)*Math.exp(-t*7)*.09:0,a=n<.3?Math.sin(n/.3*Math.PI)*.045:0;return{...Se,sx:1+o+a,sy:1-o-a}}divided(e,{form:n,lift:t}){let{split:o,talk:a}=this,i=this.small?.105:.078,r=u(e*.09)*Math.sin(u(o)*Math.PI),c=Math.max(0,-n),[l,s,v]=S_.map(h=>this.blob(h,i,r,.4-.18*c)),f=i*1.25*(1-a),p=s.r/je,d=1-b((o-.34)/.36),m=d*p*.2*c;return l.y+=m,v.y+=m,s.y+=m+d*p*(.06*Math.max(0,n)-t/2),{path:_e(l)+$e(s,n*d)+_e(v)+Re(s,l,f)+Re(s,v,f),blobs:[l,s,v],neck:f,ball:+(1-b((o-.02)/.4)).toFixed(3),eyes:+(1-b(o/.16)).toFixed(3),form:n*d,sx:p*s.sx,sy:p*s.sy}}blob(e,n,t,o){let{split:a,talk:i}=this,r=this.small?.31:.25,c=b((a-.1)/.9),l=e?P(o,n,b(a/.86)**.72):P(je,n,b(a/.82)**.8),{height:s,stretch:v}=O_(e,this.at),f=1+v*i,p=1+t*(e?.25:.12);return{x:e*r*c,y:-s*i*n*.95+(1-f)*l*.8,r:l,sx:p/Math.sqrt(f),sy:f/p}}};var k=class{constructor(e,n,t){this.x=e;this.stiffness=n;this.damping=t;this.to=e}x;stiffness;damping;v=0;to;step(e){this.v+=((this.to-this.x)*this.stiffness-this.v*this.damping)*e,this.x+=this.v*e}},z=(_,e)=>1-Math.exp(-_*e);function E(_,e,n){for(let t=Math.min(_,.05);t>1e-6;t-=e)n(Math.min(t,e))}var Qe=(_,e)=>e*Math.tanh(_/e),ie=class{yaw=new k(0,34,7.5);roll=new k(0,40,8);flare=0;was=null;out=[0,0,0];step(e,n,t,o){let[a,i]=this.was?[V(n-this.was[0]),V(t-this.was[1])]:[0,0];this.was=[n,t],this.yaw.x-=a,this.roll.x-=i,E(e,1/120,r=>{this.yaw.step(r),this.roll.step(r)}),this.flare+=(u(Math.abs(e?a/e:0)/10)*.2-this.flare)*z(e,6),this.out=[Qe(this.yaw.x,.9),this.flare,Qe(this.roll.x*.5-o*.5,.24)]}};var T0=M/6;function en(_){let e=0;for(let n=0;n<4;n++)e+=b((_-.22-n*.14)/.09);return{g:b((_-.06)/.18)*(1-b((_-.76)/.18)),turn:e*60*g}}var $=480;function I_(_,e){let n=[0];for(let t=0;t<$;t++){let o=(t+.5)/$;n.push(n[t]+o**_*(1-o)**e)}return n.map(t=>t/n[$])}var Ee=(_,e,n,t,o,a)=>({look:_,wind:e,length:n,full:t,curve:I_(o,a)}),re={once:Ee(44,.34,.64,360,1.35,2.9),twice:Ee(54,.38,.94,720,1.3,2.8)},D_=Ee(13,.42,1.55,360,2.4,3.6);function nn(_,e){let n=u(e)*$,t=Math.min($-1,Math.floor(n));return _[t]+(_[t+1]-_[t])*(n-t)}function B_(_){let e=u(_);return 1-(1-e*e*(3-2*e))**1.6}function _n({look:_,wind:e,length:n,full:t,curve:o},a){let i=B_(a/e),r=nn(o,(a-e)/n);return{angle:-_*i+(t+_)*r,crouch:i*(1-b((a-e)/(n*.22))),land:b((a-e-n*.66)/(n*.2)),isOver:a>=e+n}}function tn(_){let{look:e,wind:n,length:t,full:o,curve:a}=D_,i=n*.55;if(_>=i+t)return 0;let r=b(_/n)*(1-b((_-n*.8)/(t*.34)));return-(o*nn(a,(_-i)/t)-e*r)}var j=11,Ae=-1,F_=.95,L_=[62,178,290].map(_=>[Math.sin(_*g),-0,Math.cos(_*g)]);function G_([_,e,n],t){let o=Math.cos(t*g),a=Math.sin(t*g),i=Math.sin(j*g),r=Math.cos(j*g),c=(i*_+r*e)*(1-o);return[_*o+r*n*a+i*c,e*o-i*n*a+r*c,n*o+(i*e-r*_)*a]}var ce=class{show=0;turn=0;velocity=0;since=-1;whip=re.once;rest=0;asked=null;crouch=0;land=0;left=0;lean=new k(0,260,25);squash=new k(0,420,29);hop=new k(0,300,27);get angle(){return this.turn*Ae}get v(){return this.velocity*Ae}get busy(){return this.since>=0}get turning(){return this.busy&&this.left>5}get speed(){return u(Math.abs(this.velocity)/1250)}kick(e=1){this.busy||(this.whip=e>1?re.twice:re.once,this.since=0,this.left=this.whip.full)}step(e,n){n!==this.asked&&(this.asked=n,this.rest=0),n&&!this.busy&&(this.rest-=e)<=0&&(this.kick(n==="double"?2:1),this.rest=F_),E(e,1/240,t=>this.tick(t))}body(){let e=this.squash.x;return{sx:1-e*.8,sy:1+e,rot:this.lean.x,y:this.hop.x}}eye(){let{speed:e,crouch:n}=this;return{angle:this.angle,w:1+.5*e+.05*n,h:1-.1*e-.2*n,skew:-.05*e*Math.sign(this.v)}}paint(e){e.forEach((n,t)=>{if(this.show<.004){n.style.opacity!=="0"&&(n.style.opacity="0");return}let[o,a,i]=G_(L_[t],this.angle),r=Math.max(.16,i)*(1+this.speed*.5);n.style.opacity=(u((i+.1)/.55)*this.show).toFixed(3),n.style.transform=`translate(-50%,-50%) translate(${(o*46).toFixed(2)}cqw,${(a*46).toFixed(2)}cqw) scaleX(${r.toFixed(3)})`})}tick(e){this.busy?this.spin(e):this.land*=Math.exp(-e*16);let n=u(this.velocity/1100),{crouch:t}=this;this.lean.to=Ae*(n*7-t*6),this.squash.to=n*.095-t*.105-this.land*.05,this.hop.to=t*.02-n*.055;for(let o of[this.lean,this.squash,this.hop])o.step(e);this.show+=(u((Math.abs(this.velocity)-40)/260)-this.show)*z(e,9)}spin(e){this.since+=e;let{angle:n,crouch:t,land:o,isOver:a}=_n(this.whip,this.since);this.velocity=(n-this.turn)/e,this.turn=n,this.crouch=t,this.left=this.whip.full-n,this.land=o,a&&(this.since=-1,this.turn=this.velocity=this.crouch=this.left=0)}};var J=4,le=[0,1,2],Pe=[[.02,-.06,0,.74],[-.2,.46,-.08,.52],[.42,.36,-.08,.42],[.8,-.12,0,.35],[.54,-.48,.04,.43],[-.76,-.3,.02,.46],[-.66,.2,-.1,.31],[-.16,-.6,.08,.37],[-.38,.02,-.56,.46],[.4,-.1,-.56,.44],[.1,.4,-.5,.38],[-.42,-.42,.48,.3],[.32,-.52,.46,.27]],N_=(_,e)=>le.flatMap(n=>le.map(t=>_[t]*e[n*3]+_[3+t]*e[n*3+1]+_[6+t]*e[n*3+2]));function C_(_){let e=Math.cos(_),n=Math.sin(_),t=1-e,o=-Math.sin(j*g),a=Math.cos(j*g);return[t*o*o+e,t*o*a,n*a,t*o*a,t*a*a+e,-n*o,-n*a,n*o,e]}function on([_,e,n,t,,o]){let[a,i]=[Math.cos(_),Math.sin(_)],[r,c]=[Math.cos(e),Math.sin(e)],[l,s]=[Math.cos(n),Math.sin(n)],[v,f]=[Math.cos(o),Math.sin(o)],p=[l,-s,0,s,l,0,0,0,1],d=[1,0,0,0,r,c,0,-c,r],m=[a,0,i,0,1,0,-i,0,a];return[d,m,C_(t),[v,f,0,-f,v,0,0,0,1]].reduce(N_,p)}function U_([,,,_],e){let n=e?u((.54-_)/.26):0,t=150-108*n;return{at:[],v:[0,0,0,0,0,0],stiffness:t,damping:1.5*Math.sqrt(t),turns:e?(9+27*n)*g:0,rises:e?.05+.13*n:0}}var an=(_,e)=>e===J?_.rises:_.turns,se=class{out=new Float32Array(Pe.length*4);parts=Pe.map(U_);goal=null;kick(e){this.parts.forEach((n,t)=>{n.v[0]-=e*(2+t%3),n.v[J]+=(t%2?1.6:-1)*n.rises*9})}step(e,n,t,o){this.lag(e,n);let a=on(n);this.parts.forEach((i,r)=>this.place(i,r,n,a,t,o))}lag(e,n){let t=this.goal??=this.settle(n),o=n.map((r,c)=>c===J?r-t[c]:V(r-t[c])),a=Math.min(e,.05),i=Math.max(1,Math.ceil(a*120));for(let r=0;r<i;r++)o.forEach((c,l)=>{t[l]+=c/i;for(let s of this.parts)this.pull(s,l,t[l],e?c/e:0,a/i)})}settle(e){for(let n of this.parts)n.at=[...e];return[...e]}pull(e,n,t,o,a){let i=an(e,n)*1.5;e.v[n]+=((t-e.at[n])*e.stiffness-(e.v[n]-o*.55)*e.damping)*a,e.at[n]+=e.v[n]*a;let r=e.at[n]-t;Math.abs(r)<=i||(e.at[n]=t+Math.sign(r)*i,(e.v[n]-o)*r>0&&(e.v[n]=o))}place(e,n,t,o,a,i){let r=t.map((h,y)=>{let x=an(e,y);return x?h+x*Math.tanh((e.at[y]-this.goal[y])/x):h}),[c,l,s,v]=Pe[n],f=on(r),p=n?.016+e.rises*.16:0,d=le.map(h=>f[h*3]*c+f[h*3+1]*l+f[h*3+2]*s);d[1]+=(r[J]-t[J])/a+Math.sin(i*1.15+n*2.1)*p,d[0]+=Math.sin(i*.8+n*1.3)*p;let m=le.map(h=>o[h]*d[0]+o[3+h]*d[1]+o[6+h]*d[2]);this.out.set([...m,v+(n?.012*Math.sin(i*1.3+n*1.7):0)],n*4)}};var D={x:0,y:0,at:-1/0},rn=!1;function W_(_){D.x=_.clientX,D.y=_.clientY,D.at=performance.now()}function cn(){rn||(rn=!0,addEventListener("pointermove",W_,{passive:!0}))}var fe={w:1,h:1,tilt:0},N={yaw:0,pitch:3,roll:0,l:fe,r:fe,sx:1,sy:1,rot:0,x:0,y:0,egg:0,sq:0},ln=["yaw","pitch","roll","sx","sy","rot","x","y","egg","sq"],sn=new Set(["sx","sy","rot","x","y","egg","sq"]),w={blink:!0},fn={out:_=>1-(1-_)**5,io:_=>_<.5?8*_**4:1-(-2*_+2)**4/2,up:_=>1-(1-_)**2.4,down:_=>_**2},vn=_=>({...N,..._,l:{...fe,..._.e,..._.l},r:{...fe,..._.e,..._.r}}),R={w:1.55,h:.2},Y_=[[0,{},.3,{spin:1}]],ve=[[1.7,[[0,{yaw:30,pitch:25,roll:-13},.42],[1,{yaw:38,pitch:14,roll:-9},.3]]],[1.5,[[0,{yaw:-34,pitch:12,roll:9},.38,w],[.85,{yaw:-22,pitch:-8,roll:5},.32]]],[1.4,[[0,{yaw:7,pitch:-15,roll:11,e:{w:1.14,h:1.24},sy:1.02,sx:.99,egg:2},.5,w]]],[1.15,[[0,{yaw:-5,pitch:6,roll:8,rot:5,r:R,l:{h:1.08}},.28]]],[1.4,[[0,{yaw:-14,pitch:4,roll:-9,l:{h:.86,w:1.06},r:{h:1.1},rot:-4},.36,w],[.8,{yaw:14,pitch:4,roll:-6,l:{h:.86,w:1.06},r:{h:1.1},rot:-2},.4]]],[1.2,[[0,{yaw:58,pitch:10,roll:-8,x:.03},.4],[.75,{yaw:-6,pitch:4},.34]]],[1.3,[[0,{yaw:-18,pitch:-24,roll:9,y:.015,sx:1.03,sy:.97},.45,w]]],[1,[[0,{pitch:5,e:R,sx:1.05,sy:.95,y:.015},.3]]]],pn={spin:[1/0,Y_],whirl:[1/0,[[0,{pitch:2},.3]]],twirl:[1/0,[[0,{pitch:2},.3]]],ponder:[4.8,[[0,{yaw:-30,pitch:26,roll:-12,rot:-6,egg:5,e:{h:.86}},.42,w],[1,{yaw:-42,pitch:14,roll:-10,rot:-7,egg:5,l:{h:.6},r:{h:.9}},.34],[1.65,{yaw:32,pitch:27,roll:12,rot:7,egg:5,e:{h:.86}},.45,w],[2.65,{yaw:6,pitch:-3,e:{w:1.06,h:.6},sx:1.05,sy:.95},.34],[3.3,{yaw:4,pitch:15,e:{w:1.1,h:1.16},sx:.95,sy:1.07,y:-.03,egg:4},.34],[4.15,{yaw:-12,pitch:8},.4,w]]],read:[3.6,[...[-34,-12,11,33].map((_,e)=>[e*.27,{yaw:_,pitch:0,sx:1.05,sy:.95,sq:4},.2]),[1.12,{yaw:-34,pitch:-13,sx:1.05,sy:.95,sq:4},.26,{ease:"io"}],...[-10,13,33].map((_,e)=>[1.44+e*.27,{yaw:_,pitch:-13,sx:1.05,sy:.95,sq:4},.2]),[2.35,{yaw:3,pitch:9,e:{w:1.07,h:1.12},sx:.98,sy:1.04},.36,w],[3.2,{yaw:-34,pitch:0,sx:1.05,sy:.95,sq:4},.36]]],wonder:[4.2,[[0,{},.3],[.34,{sx:1.07,sy:.92,pitch:-8,rot:3},.18],[.52,{yaw:32,pitch:28,roll:13,rot:-11,sx:.97,sy:1.05,e:{w:1.15,h:1.25}},.45],[1.7,{yaw:0,pitch:5,roll:8,rot:-8,l:{h:.8},r:{h:1.3,w:1.1}},.4,w],[2.7,{yaw:30,pitch:27,roll:12,rot:-10,e:{h:1.1}},.38,w],[3.6,{},.45]]],stamp:[4.2,[[0,{},.3],[.4,{pitch:33,e:{w:1.15,h:1.3},sy:1.04,sx:.98},.36],[.98,{pitch:8,sx:1.18,sy:.77,e:R},.09],[1.14,{pitch:24,sx:.97,sy:1.04},.42],[1.55,{pitch:28,roll:7,rot:3},.4,w],[2.35,{pitch:26,yaw:10,roll:5,rot:-3},.34],[3.02,{yaw:38,pitch:4,roll:5,rot:4},.3],[3.34,{yaw:40,pitch:-22,roll:7,rot:5,e:{h:1.08}},.26],[3.84,{},.36,w]]],down:[4.2,[[0,{yaw:-16,pitch:-26,roll:6,y:.02},.45],[.95,{yaw:18,pitch:-25,roll:-6,y:.02},.42],[1.7,{yaw:2,pitch:12,e:{h:1.15}},.38,w],...[2.35,2.6].flatMap(_=>[[_,{y:-.055,pitch:8,sx:.98,sy:1.03},.12,{ease:"up"}],[_+.12,{sx:1.05,sy:.95,pitch:4},.12,{ease:"down"}]]),[2.95,{yaw:42,pitch:2,roll:-8,e:{h:.75}},.42],[3.7,{},.45,w]]],surprise:[2.6,[[0,{},.1],[.1,{sx:1.17,sy:.8,pitch:-8,e:{h:.6,w:1.1}},.16],[.28,{y:-.27,sx:.87,sy:1.16,pitch:12,egg:5,e:{w:1.16,h:1.26}},.27,{ease:"up"}],[.55,{sx:.95,sy:1.06,pitch:4,e:{w:1.16,h:1.26}},.17,{ease:"down"}],[.72,{sx:1.16,sy:.85,pitch:-2,e:{w:1.18,h:1.18}},.08],[.82,{pitch:5,e:{w:1.16,h:1.26}},.4],[1.3,{yaw:-24,pitch:5,e:{w:1.13,h:1.22}},.2],[1.55,{yaw:24,pitch:5,e:{w:1.13,h:1.22}},.24],[1.95,{pitch:4,e:{w:1.1,h:1.15}},.35,w]]],sleep:[5.6,[[0,{e:{h:.75}},.5],[.55,{pitch:-6,e:{h:.4,w:1.15},rot:3},.6],[1.2,{pitch:-18,roll:6,rot:9,x:.02,y:.03,e:R},.7],...[1.9,2.7,3.4].map((_,e)=>[_,{pitch:-18+(e%2?2:0),roll:6,rot:9,x:.02,y:.03,e:R,sx:e%2?1:1.03,sy:e%2?.98:1.04},.8,{ease:"io"}]),[4,{yaw:8,pitch:-4,roll:6,rot:8,x:.02,y:.03,l:R,r:{h:.7}},.35],[4.55,{pitch:-19,roll:6,rot:9,x:.02,y:.03,e:R},.5],[5.2,{e:{h:.75}},.4]]],shake:[2.4,[[0,{e:{h:.6,w:1.1},sx:1.04,sy:.95},.1],...[-38,38,-28,19].map((_,e)=>[.1+e*.13,{yaw:_,pitch:0,x:_/760,rot:_/8,e:{h:.6,w:1.1}},.13,{ease:"io"}]),[.64,{pitch:-15,y:.025,sx:1.05,sy:.93,l:{h:.75,tilt:20},r:{h:.75,tilt:-20}},.45],[1.45,{pitch:9,roll:5,y:.01,l:{h:.95,tilt:14},r:{h:.95,tilt:-14}},.4,w],[2.1,{},.3]]],gear:[4,[[0,{pitch:4},.3],[.9,{yaw:-10,pitch:-12,e:{h:.78}},.4],[2,{yaw:12,pitch:-10,e:{h:.78}},.4],[3.1,{pitch:6},.4]]],poke:[1.5,[[0,{sx:1.14,sy:.8,pitch:2,e:{w:1.4,h:.22}},.12],[.34,{y:-.16,sx:.93,sy:1.09,pitch:14,e:{w:1.1,h:1.16}},.2,{ease:"up"}],[.54,{sx:.97,sy:1.04,pitch:6,e:{w:1.1,h:1.16}},.17,{ease:"down"}],[.71,{sx:1.08,sy:.92,pitch:2},.08],[.8,{},.5]]],tick:[1.6,[[0,{yaw:24,pitch:-10,roll:5,e:{h:.94}},.3],[.36,{yaw:30,pitch:2,roll:6,sx:1.05,sy:.93,rot:3,e:{h:.8}},.14],[.54,{yaw:22,pitch:15,roll:3,y:-.07,sx:.96,sy:1.06,rot:-2,e:{w:1.24,h:.5}},.2,{ease:"up"}],[.76,{yaw:20,pitch:6,y:0,sx:1.05,sy:.94,e:{w:1.24,h:.46}},.13,{ease:"down"}],[.9,{yaw:18,pitch:6,e:{w:1.14,h:.72}},.32]]],dots:[3.6,[[0,{},.3]]],roll:[3.1,[[0,{pitch:3,x:.03,rot:2,sx:1.04,sy:.955},.4],[.42,{pitch:3,x:-.05,y:-.035,sx:.985,sy:1.02},.5],[1.05,{pitch:3,sx:1.015,sy:.985},.6],[1.75,{pitch:3},.5,w]]]},mn=new Set(ve.map(([,_],e)=>[_,e]).filter(([_])=>_.some(([,e])=>e.e===R||e.r===R||e.l===R)).map(([,_])=>_));var X_=3e3,V_=.2,K_={whirl:"slow",twirl:"double"},Z=(_,e,n)=>Math.sin(_/e*M+n),C=(_,e,n)=>_+(e-_)*n,un=_=>_==="idle"||_==="watch";function $_(_){return _<0||_>1?1:_<.45?1-_/.45:(_-.45)/.55}function j_(_,e,n,t){let o={...e};for(let a of ln)o[a]=C(_[a],e[a],sn.has(a)?t:n);for(let a of["l","r"]){let i=_[a],r=e[a];o[a]={w:C(i.w,r.w,n),h:C(i.h,r.h,n),tilt:C(i.tilt,r.tilt,n)}}return o}var pe=class{local=0;rolled=0;phase=Math.random()*9;spinner=new ce;act="";start=0;index=-1;shots=[];span=1;from=N;to=N;now=N;shotAt=0;blinkAt=-9;nextBlink=1e9;deck=[];rest=0;constructor(){cn()}step(e,n,t,o){let a=e!==this.act;this.advance(e,n,a),this.cue(n);let i=this.pose(n);this.now=i;let{yaw:r,pitch:c,roll:l}=o&&performance.now()-D.at<X_?this.lookAtPointer(i,o(),t):i;return this.tumble(e,t,a),this.spin(e,n,t),{p:i,...this.sway(r,c,l,n),lid:this.lid(e,n)}}advance(e,n,t){if(t)this.act=e,this.begin(n);else if(n-this.start>=this.span){let o=(n-this.start)%this.span;this.begin(un(e)?n:n-o)}this.local=n-this.start}begin(e){un(this.act)?this.deal():this.act&&([this.span,this.shots]=pn[this.act]),this.start=e,this.index=-1}deal(){if(!this.deck.length){let t=ve.map((o,a)=>a).filter(o=>!mn.has(o));this.deck=t.sort(()=>Math.random()-.5)}let[e,n]=ve[this.deck.pop()];this.shots=[...n,[e,{yaw:(Math.random()-.5)*10,pitch:2+Math.random()*5},.45]],this.span=e+1.2+Math.random()*2.6}cue(e){let n=this.index;for(;n+1<this.shots.length&&this.shots[n+1][0]<=this.local;)n++;if(n===this.index)return;let[,t,,o]=this.shots[n];this.index=n,this.shotAt=e,this.from=this.now,this.to=vn(t),o?.spin&&this.spinner.kick(o.spin),o?.blink&&this.blink(e)}pose(e){let[,,n=.45,t]=this.shots[this.index],o=fn[t?.ease??"out"],a=e-this.shotAt,i=o(u(a/n)),r=t?.ease||n<.2?i:o(u((a-.04)/(n*1.3)));return j_(this.from,this.to,i,r)}lookAtPointer(e,n,t){let o=D.x-n.left-n.width/2,a=D.y-n.top-n.height/2,i=Math.hypot(o,a)||1,r=i/(i+n.width*.7),c=Math.min(1,t*14),l=C(e.yaw,o/i*50*r,c),s=C(e.pitch,-a/i*38*r,c);return this.now={...e,yaw:l,pitch:s},this.from=this.to={...N,yaw:l,pitch:s},{yaw:l,pitch:s,roll:-l*.2}}tumble(e,n,t){let o=e==="roll"?tn(this.local):0;if(t){let a=this.rolled-o;this.rest=a-360*Math.round(a/360)}this.rest*=Math.exp(-n*7),this.rolled=e!=="roll"&&Math.abs(this.rest)<.05?0:o+this.rest}spin(e,n,t){let o=this.spinner.turning;this.spinner.step(t,K_[e]??null),!(!o||this.spinner.turning)&&(this.blinkAt=n,this.nextBlink=n+7+Math.random()*6)}sway(e,n,t,o){let a=this.phase;return{yaw:e+(Z(o,11.3,a)*4.5+Z(o,3.7,a*2)*1.7),pitch:n+(Z(o,9.1,a*3)*3.4+Z(o,4.3,a)*1.3),roll:t+Z(o,13.7,a*4)*2.2}}lid(e,n){return this.nextBlink>n+14&&(this.nextBlink=n+3+Math.random()*5),n>this.nextBlink&&this.blink(n),this.spinner.turning||e==="roll"&&this.local<1.6?1:$_((n-this.blinkAt)/V_)}blink(e){e-this.blinkAt<=6.5||(this.blinkAt=e,this.nextBlink=e+7+Math.random()*6)}};var Oe=[[[.75,-.45],[-.7,.5]],[[-.6,-.75],[.8,.45]],[[.1,.95],[.25,-.9]],[[.85,.2],[-.85,-.25]],[[-.85,.3],[.5,-.8]]],J_=new Set(["gear","whirl","twirl"]),Z_=[[.12,0],[-.12,0]],dn=.5,me=class{constructor(e,n){this.pull=e;this.drag=n}pull;drag;at=[0,-.5];v=[0,0];was=null;moved=[0,0];throw(e,n){this.v[0]+=e,this.v[1]+=n}step(e,n,t){e&&this.was&&this.carry(e,t),this.was=t,E(e,1/240,o=>this.tick(o,n))}carry(e,n){for(let t of[0,1]){let o=(n[t]-this.was[t])/e;this.v[t]-=Math.max(-5,Math.min(5,(o-this.moved[t])*1.7)),this.moved[t]+=(o-this.moved[t])*z(e,60)}}tick(e,n){for(let r of[0,1])this.v[r]+=((n[r]-this.at[r])*this.pull-this.v[r]*this.drag)*e,this.at[r]+=this.v[r]*e;let t=Math.hypot(...this.at);if(t<=1)return;let[o,a]=[this.at[0]/t,this.at[1]/t],i=this.v[0]*o+this.v[1]*a;this.at=[o,a],i>0&&this.throw(-o*i*(1+dn),-a*i*(1+dn))}},ue=class{eyes=[new me(70,3.4),new me(46,2.6)];look=0;until=0;get out(){return this.eyes.flatMap(({at:e})=>e)}rattle(e){this.eyes[0].throw(9+e*8,12),this.eyes[1].throw(-11+e*8,9)}step(e,n,t,o){n>this.until&&(this.look=(this.look+1+Math.floor(Math.random()*(Oe.length-1)))%Oe.length,this.until=n+2.4+Math.random()*2.6);let a=this.homes(n,t);this.eyes.forEach((i,r)=>i.step(e,a[r],o[r]))}homes(e,n){if(n==="surprise")return Z_;if(!J_.has(n))return Oe[this.look];let[t,o]=[e*7,1.9-e*5.6];return[[Math.cos(t),Math.sin(t)],[Math.cos(o),Math.sin(o)]]}};var Q_=1.5,hn=1/120,gn=1e4,et=[[255,74,84],[255,128,160]],bn=[[255,180,128],[255,190,208]],nt={yaw:0,pitch:0,roll:0,turn:0,sx:1,sy:1,x:0,y:0,lean:0,lid:1,pulse:0,wobx:0,woby:0,wobz:0},xn=(_,e)=>e*Math.tanh(_/e),de=class{constructor(e,n=!1,t=0){this.id=e;let{stiffness:o,damping:a}=this.kind=Te[e];this.clay=new ae(n),this.form.x=this.form.to=t,e==="cloud"&&(this.lobes=new se),e==="googly"&&(this.pupils=new ue),this.stretch=new k(1,o*2.2,a*1.7),this.lean=new k(0,o*1.3,a*1.3),this.wobble=new k(0,o*.8,a*.7)}id;player=new pe;act="idle";tint=[0,1,1,0];dark=!1;soften=0;seed=Math.random()*20;kind;cloth=new ie;pupils=null;lobes=null;form=new k(0,170,13);clay;shown={...nt,rolled:0,w:1,look:[1,1,1,1],brow:[0,0],t:0,burst:0,whirl:0,move:0,wind:0,pull:0,gear:0,cog:0,tone:null,dough:Se};t=Math.random()*30;frame=0;was="";poked=-9;pulse=0;burst=0;change=0;wind=0;pull=0;height=0;shiver=0;stretch;lean;wobble;bend=new k(0,190,9.5);smoothed={pulse:0,y:0,z:0,move:0};lag={yaw:0,pitch:0};poke(e=0){this.pupils?.rattle(e),this.lobes?.kick(e),this.poked=this.t,this.pulse=1,this.burst=1,this.stretch.v-=3,this.lean.v-=e*3,this.wobble.v+=e*8}step(e,n){this.t+=e;let{t}=this,o=t-this.poked<Q_?"poke":this.act,a=this.player.step(o,t,e,o==="idle"||o==="watch"?n:null);this.follow(a,e);let i=this.clay.step(o,t,e,{form:this.form.x*(1-u(this.shown.gear)),lift:this.shown.y}),r=o==="gear"?en(this.player.local%4/4):{g:0,turn:0};this.notice(o);let c=this.grow(r.g,e),l=this.strain(o,r.g,e);return this.isDue(o,i)?(this.shown=this.show(a,i,c,r.turn,l,this.toneOf(o)),this.trail(e),this.pupils&&this.dangle(this.pupils,e,o),!0):!1}get isWobbly(){return this.id==="jelly"||this.id==="bubble"||!!this.pupils}follow({p:e,yaw:n,pitch:t,roll:o},a){this.land(e,a),this.stretch.to=e.sy,this.lean.to=(e.rot+o*.3)*g+Math.sin(this.lag.yaw*g)*.06,this.wobble.to=u((this.lag.yaw-n)*.006,-.35,.35),this.pupils&&this.jiggle(a),E(a,hn,i=>this.tick(i)),this.lag.yaw+=(n-this.lag.yaw)*z(a,10),this.lag.pitch+=(t-this.lag.pitch)*z(a,10)}land(e,n){let t=Math.max(0,-e.y*(this.kind.float?1.1:1.35)),o=n?(t-this.height)/n:0;this.height>.02&&t<=.004&&o<-.5&&(this.stretch.v+=o*.3,this.wobble.v+=this.lean.x*9,this.pulse=Math.max(this.pulse,.35)),this.height=t}notice(e){e!==this.was&&(this.was&&!(this.pupils&&e==="dots")&&this.startle(),this.was=e)}startle(){this.change=1;let e=Math.random()<.5?-1:1;this.isWobbly&&(this.wobble.v+=e*5,this.stretch.v-=1.6),this.lobes?.kick(e*1.3)}grow(e,n){return this.isWobbly?(this.bend.to=e,E(n,hn,t=>this.bend.step(t)),u(this.bend.x,0,1.12)):e}strain(e,n,t){let o=Math.min(1,Math.abs(this.player.spinner.v)/420),a=Math.max(this.smoothed.move,4*n*(1-n)),i=e==="gear"||e==="roll";return this.wind+=t*(a*26+o*30),this.pull+=(Math.max(o,i?1:0)-this.pull)*z(t,5),a}isDue(e,{blobs:n}){let t=this.player.spinner.busy||e==="dots"||e==="roll"||n.length>0,o=Math.floor(this.t*(t?gn:this.kind.fps??gn));return o===this.frame?!1:(this.frame=o,!0)}toneOf(e){let n=this.pupils?.3:1,t=(o,a)=>Math.sin(Math.PI*this.player.local/o)**2*a;return e==="shake"?[t(1.2,.62),...et]:e==="wonder"?[t(2.1,.8*n),...bn]:e==="sleep"?[t(2.8,.8*n),...bn]:null}show({p:e,yaw:n,pitch:t,roll:o,lid:a},i,r,c,l,s){let{t:v,smoothed:f}=this,{spinner:p,rolled:d}=this.player,m=p.body(),h=p.eye(),y=1+xn(this.stretch.x-1,this.kind.give??.24),x=e.sx*Math.sqrt(e.sy/y);return{yaw:n*g,pitch:t*g,roll:o*g,turn:p.angle*g,sx:x*m.sx,sy:y*m.sy,x:e.x+Math.sin(this.lag.yaw*g)*.03,y:this.lift(e,y*m.sy,m.y),lean:this.lean.x+m.rot*g,lid:a*i.eyes,pulse:f.pulse,wobx:this.wobble.x,woby:f.y,wobz:f.z,rolled:d*g,w:h.w*u(i.eyes*3),look:[e.l.w,e.l.h*h.h,e.r.w,e.r.h*h.h],brow:[e.l.tilt*g,e.r.tilt*g],t:v,burst:this.burst,whirl:u(p.v/900,-1.1,1.1),move:l,wind:this.wind,pull:this.pull,gear:r,cog:c,tone:s,dough:i}}lift(e,n,t){let{float:o=0}=this.kind,a=Math.min(0,-e.y*2),i=Math.max(.12,2.27-2*n-o);return xn(this.height,i)+a*.4-t*2+o+Math.sin(this.t*1.5+this.seed)*o*.6}trail(e){let{yaw:n,pitch:t,roll:o,turn:a,y:i,rolled:r,sy:c}=this.shown;this.id==="ghost"&&this.cloth.step(e,n+a,r,this.wobble.x),this.lobes?.step(e,[n,t,o,a,i,r],c,this.t)}jiggle(e){if(this.act==="dots"){this.wobble.to=0;for(let n of[this.wobble,this.lean,this.stretch])n.x+=(n.to-n.x)*z(e,16),n.v*=Math.exp(-e*16);return}this.wobble.to=this.wobble.to*2.2+Math.sin(this.t*2.6)*.1,!(this.t<this.shiver)&&(this.shiver&&(this.wobble.v+=Math.random()<.5?-2.2:2.2,this.stretch.v-=.9),this.shiver=this.t+1.8+Math.random()*2.4)}dangle(e,n,t){let{yaw:o,pitch:a,turn:i,x:r,y:c,sx:l,sy:s,lean:v,wobx:f,rolled:p}=this.shown,d=[-1,1].map(m=>{let h=Math.sin(o+i+m*this.kind.eye[2])*l,y=Math.sin(a+.08)*s,[x,O]=[Math.cos(p),Math.sin(p)];return[h*x+y*O+r*2+v*s-f*.4,y*x-h*O+c+s]});e.step(n,this.t,t,d)}tick(e){for(let o of[this.stretch,this.lean,this.wobble,this.form])o.step(e);let{smoothed:n}=this,t=u((Math.abs(this.stretch.v)+Math.abs(this.wobble.v))*.22,0,1.4);n.pulse+=(this.pulse-n.pulse)*z(e,13),n.y+=(this.stretch.v*.1-n.y)*z(e,13),n.z+=(t-n.z)*z(e,5),n.move+=(this.change-n.move)*z(e,11),this.change*=Math.exp(-e*4.2),this.pulse*=Math.exp(-e*2.1),this.burst*=Math.exp(-e*2.6)}};var he=new Set,yn=0;function wn(_){yn=he.size?requestAnimationFrame(wn):0;for(let e of he)e(_)}function kn(_){return he.add(_),yn||=requestAnimationFrame(wn),()=>{he.delete(_)}}function zn(_,e){let n=new IntersectionObserver(t=>e(t[t.length-1].isIntersecting),{rootMargin:"40px"});return n.observe(_),()=>n.disconnect()}var Mn=()=>matchMedia("(prefers-reduced-motion: reduce)").matches;var A=48,U=8;function Tn(){let _=new Uint8Array(A**3),e=Float32Array.from({length:U**3*3},()=>.1+Math.random()*.8),n=[-1,0,1],t=r=>(r+U)%U;function o(r,c,l){let s=Math.floor(r),v=Math.floor(c),f=Math.floor(l),p=9;for(let d of n)for(let m of n)for(let h of n){let y=((t(f+d)*U+t(v+m))*U+t(s+h))*3,x=s+h+e[y]-r,O=v+m+e[y+1]-c,ee=f+d+e[y+2]-l;p=Math.min(p,x*x+O*O+ee*ee)}return p}let a=U/A,i=0;for(let r=0;r<A;r++)for(let c=0;c<A;c++)for(let l=0;l<A;l++)_[i++]=255*u(1-o(l*a,c*a,r*a)*.95);return _}var Q=15e3,Hn=14,Ie={bytes:40,parts:[{size:3,offset:0},{size:3,offset:12},{size:4,offset:24}]},Rn=340,qn=2.39996,ge=_=>Math.round(u(_/900,.16,1)*Q),De=(_,e)=>_+Math.random()*(e-_),_t=(_,e)=>_[0]*e[0]+_[1]*e[1]+_[2]*e[2];function Sn(_,e){let n=1-2*(_+.5)/e,t=Math.sqrt(1-n*n);return[Math.cos(_*qn)*t,n,Math.sin(_*qn)*t]}function tt(_,e){let n=Sn(e,Rn).map(o=>o+De(-.05,.05)),t=Math.hypot(...n);return n.map(o=>o/t)}function ot(_,e){let n=-2,t=0;return _.forEach((o,a)=>{let i=_t(o,e)+De(0,.004);i<=n||(n=i,t=a)}),t}function En(){let _=Array.from({length:Rn},tt),n=Array.from({length:Q},(t,o)=>o).sort(()=>Math.random()-.5).map(t=>{let o=Sn(t,Q),a=ot(_,o),i=[Math.random(),Math.random(),Math.random()],r=u(.35+a*.618%1*.5+De(-.15,.15));return[...o,..._[a],...i,r]});return new Float32Array(n.flat())}var be=(_,e)=>_==="plush"?e*2:e;function xe(_,e){(_.width!==e||_.height!==e)&&(_.width=_.height=e)}var at={snowball:1.9,ghost:2,yarn:1.4,googly:1.42};function An({id:_,form:e,lobes:n}){if(!n)return(at[_]??1.25)*(1+.3*Math.abs(e.x));let{out:t}=n,o=1.02;for(let a=0;a<t.length;a+=4)o=Math.max(o,Math.hypot(t[a],t[a+1],t[a+2])+t[a+3]);return o+.42}var Pn=_=>{let e=(219+_)%360,n=.756+.18*Math.min(1,Math.min(_,360-_)/40),t=n*.402;return[0,8,4].map(o=>{let a=(o+e/30)%12;return 255*(.598-t*Math.max(-1,Math.min(a-3,9-a,1)))})};function Be(_){let[e,n,t]=_.map(r=>Math.pow(r/255,2.2)),o=Math.cbrt(.4122*e+.5363*n+.0515*t),a=Math.cbrt(.2119*e+.6807*n+.1074*t),i=Math.cbrt(.0883*e+.2817*n+.63*t);return[.2105*o+.7936*a-.0041*i,1.978*o-2.4286*a+.4506*i,.0259*o+.7828*a-.8087*i]}function it(_,e){if(_<=0||_>=360)return[0,e,1,0];let[n,t,o]=Be(Pn(0)),[a,i,r]=Be(Pn(_)),c=Math.atan2(r,i)*180/Math.PI,l=(c-Math.atan2(o,t)*180/Math.PI+720)%360,s=Math.min(1,Math.min(_,360-_)/20);return[l,e*(1+(Math.max(.8,Math.min(1.35,Math.hypot(i,r)/Math.hypot(t,o)))-1)*s),1+(Math.min(1.12,Math.log(n+(a-n)*.7)/Math.log(n))-1)*s,1.6*Math.max(0,1-Math.abs(c-98)/42)]}var On=(_,e,n)=>{let t=Math.max(0,Math.min(1,(n-_)/(e-_)));return t*t*(3-2*t)};function B(_,[e,n,t,o]){if(!e&&n===1)return _;let[a,i,r]=Be(_),c=On(.015,-.03,r),l=e*Math.PI/180-o*Math.max(0,.62-a),s=(i*Math.cos(l)-r*Math.sin(l))*n,v=(i*Math.sin(l)+r*Math.cos(l))*n;a+=(Math.pow(Math.max(a,.001),t)-a)*On(.15,.5,a);let f=m=>{let h=(a+(.3963*s+.2158*v)*m)**3,y=(a-(.1056*s+.0639*v)*m)**3,x=(a-(.0895*s+1.2915*v)*m)**3;return[4.0767*h-3.3077*y+.231*x,-1.2684*h+2.6098*y-.3413*x,-.0042*h-.7034*y+1.7076*x]},p=m=>Math.min(...m)>-.004&&Math.max(...m)<1.004,d=f(1);if(!p(d)){let m=0,h=1;for(let y=0;y<9;y++){let x=(m+h)/2;p(f(x))?m=x:h=x}d=f(m)}return d.map((m,h)=>_[h]+(255*Math.pow(Math.max(0,Math.min(1,m)),1/2.2)-_[h])*c)}var rt=_=>[1,3,5].map(e=>parseInt(_.slice(e,e+2),16)),Fe=(_,e)=>"#"+B(rt(_),e).map(n=>Math.round(n).toString(16).padStart(2,"0")).join("")+_.slice(7);var Ge=.494,In=.004,ct=.8,lt={cloud:.42,ghost:.42,snowball:.42,jelly:.6,bubble:.6,googly:.25},st=[0,0,0,0],Le={x:0,y:0,r:.001,sx:1,sy:1},ft={shake:[244,128,142],rest:[255,201,164]},ye=_=>_.map(e=>e/255),vt=_=>[1,3,5].map(e=>parseInt(_.slice(e,e+2),16));function Dn(_,e,n=[0,0]){let t=_.shown,o=_.id==="plush"?_.soften:0,[a,i,r]=_.kind.eye,[c,l,s,v]=_.tint;return{head:[t.yaw,t.pitch,t.roll,t.turn],body:[t.sx,t.sy,t.y,t.lean],fx:[t.lid,t.pulse,_.dark?1:0,t.burst],eye:[a*(1+.16*o)*(_.pupils?Math.min(t.w,1.04):t.w),i*(1+.16*o),r,o],look:t.look,tint:[c*g,l,s,v],wob:[t.wobx,t.woby,t.wobz],reach:An(_),motion:[t.move,t.wind%6283.1853,t.pull],roll:t.rolled,gear:[t.gear,t.cog],brow:t.brow,form:[_.form.x,5.1*(_.kind.frame??.56)/.6],size:[e,e],pupils:_.pupils?.out??st,cloth:_.cloth.out,time:t.t,seed:_.seed,slack:0,origin:n}}function pt(_,e){let{tone:n}=_.shown;if(!n||n[0]<=In)return{edge:[0,0,0,0],soft:[0,0,0,0],crisp:0};let[t,o,a]=n;if(_.id!=="flat")return{edge:[...ye(o),t],soft:[...ye(a),0],crisp:0};let i=ft[_.act==="shake"?"shake":"rest"],r=Math.min((.53-.19*b(t/.75))/.48,1+1/e);return{edge:[...ye(i),1],soft:[0,0,0,0],crisp:r}}function mt({blobs:[_,e],neck:n}){let t=Math.hypot(e.x-_.x,e.y-_.y)/(e.r+_.r);return ct*n*b(t)}var Ne=(_,e)=>e*(_.kind.frame??.56),Bn=({shown:{dough:_,tone:e}})=>_.blobs.length>0||!!e&&e[0]>In;function Fn(_,e,n=[0,0]){let{dough:t,x:o}=_.shown,a=Ne(_,e),i=t.blobs.length>0,r=i?t.blobs:[Le,Le,Le],c=i?ye(B(vt(_.kind.dot),_.tint)):[0,0,0],{edge:l,soft:s,crisp:v}=pt(_,a);return{dots:r.map(f=>[f.x,f.y,f.r*f.sx,f.r*f.sy]),dye:[...c,lt[_.id]??.85],edge:l,soft:s,ball:[t.sx,t.sy,o,t.ball],size:e,em:a,middle:e*Ge,show:i?b((1-t.ball)/.7):0,neck:i?mt(t):0,crisp:v,origin:n,form:t.form}}function Ln(_,e){let n=.0085*Math.sqrt(Q/ge(e))*(1+.8*_.soften);return{whirl:_.shown.whirl,thick:n}}function we(_){let e=Object.values(_).flat(2),n=new Float32Array(Math.ceil(e.length/4)*4);return n.set(e),n}var i_={chrome:()=>Promise.resolve().then(()=>(Nn(),Gn)),clay:()=>Promise.resolve().then(()=>(Un(),Cn)),finish:()=>Promise.resolve().then(()=>(Yn(),Wn)),ghost:()=>Promise.resolve().then(()=>(Vn(),Xn)),hair:()=>Promise.resolve().then(()=>($n(),Kn)),ice:()=>Promise.resolve().then(()=>(Jn(),jn)),jelly:()=>Promise.resolve().then(()=>(Qn(),Zn)),nova:()=>Promise.resolve().then(()=>(n_(),e_)),plush:()=>Promise.resolve().then(()=>(t_(),__)),yarn:()=>Promise.resolve().then(()=>(a_(),o_))};var Ce=8,Mt=2048;function r_(_){let e=_.map(c=>{let l=Bn(c.actor);return{...c,isFinished:l,size:l?c.px:be(c.actor.id,c.px)}}),n=Math.max(Mt,...e.map(({size:c})=>c)),t=0,o=0,a=0,i=0;return{tiles:e.sort((c,l)=>l.size-c.size).map(c=>{t+c.size>n&&(t=0,o+=a+Ce,a=0);let l={...c,x:t,y:o};return t+=c.size+Ce,a=Math.max(a,c.size),i=Math.max(i,t),l}),width:i,height:o+a+Ce}}var W={OrbBlock:0,LobesBlock:1,HairBlock:2,FinishBlock:3},qt=500,Tt=3,Ht=`#version 300 es
void main() {
  vec2 corner = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
  gl_Position = vec4(corner * 2.0 - 1.0, 0.0, 1.0);
}`,ke=class{constructor(e,n){this.gl=e;this.source=n;this.link()}gl;source;program=null;tries=[];asked=0;failed=!1;get ready(){if(this.program||this.failed)return!!this.program;let e=this.tries.find(n=>this.isLinked(n));return e?this.accept(e):this.tries.length<Tt&&performance.now()-this.asked>qt&&this.link(),!!this.program}use(){this.gl.useProgram(this.program)}isLinked(e){let n=this.gl.getExtension("KHR_parallel_shader_compile");return!n||this.gl.getProgramParameter(e,n.COMPLETION_STATUS_KHR)}accept(e){let{gl:n}=this;if(n.getProgramParameter(e,n.LINK_STATUS)){this.program=e;let t=n.getProgramParameter(e,n.ACTIVE_UNIFORM_BLOCKS);for(let o=0;o<t;o++)n.uniformBlockBinding(e,o,W[n.getActiveUniformBlockName(e,o)])}else this.failed=!0,console.error("orbling: a shader did not compile",n.getProgramInfoLog(e))}link(){let{gl:e,source:n}=this,t=e.createProgram();this.attach(t,e.VERTEX_SHADER,n.vertex??Ht),this.attach(t,e.FRAGMENT_SHADER,n.fragment),e.linkProgram(t),e.flush(),this.tries.push(t),this.asked=performance.now()}attach(e,n,t){let{gl:o}=this,a=o.createShader(n);o.shaderSource(a,t),o.compileShader(a),o.attachShader(e,a)}};var F=class{constructor(e,n){this.gl=e;this.slot=n;this.buffer=e.createBuffer()}gl;slot;buffer;write(e){let{gl:n,buffer:t,slot:o}=this;n.bindBufferBase(n.UNIFORM_BUFFER,o,t),n.bufferData(n.UNIFORM_BUFFER,e,n.DYNAMIC_DRAW)}};function c_(_,e,n){let t=_.createTexture(),o=_.createFramebuffer();_.activeTexture(_.TEXTURE0),_.bindTexture(_.TEXTURE_2D,t),_.texStorage2D(_.TEXTURE_2D,1,_.RGBA8,e,e);for(let a of[_.TEXTURE_MIN_FILTER,_.TEXTURE_MAG_FILTER])_.texParameteri(_.TEXTURE_2D,a,_.LINEAR);for(let a of[_.TEXTURE_WRAP_S,_.TEXTURE_WRAP_T])_.texParameteri(_.TEXTURE_2D,a,_.CLAMP_TO_EDGE);if(_.bindFramebuffer(_.FRAMEBUFFER,o),_.framebufferTexture2D(_.FRAMEBUFFER,_.COLOR_ATTACHMENT0,_.TEXTURE_2D,t,0),n){let a=_.createRenderbuffer();_.bindRenderbuffer(_.RENDERBUFFER,a),_.renderbufferStorage(_.RENDERBUFFER,_.DEPTH_COMPONENT24,e,e),_.framebufferRenderbuffer(_.FRAMEBUFFER,_.DEPTH_ATTACHMENT,_.RENDERBUFFER,a)}return{frame:o,picture:t}}function l_(_){let e=_.createTexture();_.activeTexture(_.TEXTURE0),_.bindTexture(_.TEXTURE_3D,e),_.pixelStorei(_.UNPACK_ALIGNMENT,1),_.texImage3D(_.TEXTURE_3D,0,_.R8,A,A,A,0,_.RED,_.UNSIGNED_BYTE,Tn());for(let n of[_.TEXTURE_MIN_FILTER,_.TEXTURE_MAG_FILTER])_.texParameteri(_.TEXTURE_3D,n,_.LINEAR)}function s_(_){let e=_.createVertexArray();return _.bindVertexArray(e),_.bindBuffer(_.ARRAY_BUFFER,_.createBuffer()),_.bufferData(_.ARRAY_BUFFER,En(),_.STATIC_DRAW),Ie.parts.forEach(({size:n,offset:t},o)=>{_.enableVertexAttribArray(o),_.vertexAttribPointer(o,n,_.FLOAT,!1,Ie.bytes,t),_.vertexAttribDivisor(o,1)}),_.bindVertexArray(null),e}var Rt=[0,0,0,0],f_=[1],ze=class{lost=!1;canvas=document.createElement("canvas");gl;programs=new Map;pads=new Map;orb;lobes;hair;finish;coat=null;hasPuffs=!1;hasTurn=!0;constructor(){let e=this.canvas.getContext("webgl2",{antialias:!1,powerPreference:"high-performance"});if(!e)throw new Error("orbling needs WebGL 2");this.gl=e,this.orb=new F(e,W.OrbBlock),this.lobes=new F(e,W.LobesBlock),this.hair=new F(e,W.HairBlock),this.finish=new F(e,W.FinishBlock),this.canvas.addEventListener("webglcontextlost",()=>this.lost=!0)}begin(){this.hasTurn=!0}ready(e){return["finish",e,...e==="plush"?["hair"]:[]].every(t=>this.program(t)?.ready)}paint(e){let{gl:n}=this,{tiles:t,width:o,height:a}=r_(e);this.grow(o,a),n.bindFramebuffer(n.FRAMEBUFFER,null),n.clearBufferfv(n.COLOR,0,Rt),n.clearBufferfv(n.DEPTH,0,f_);for(let i of t)this.draw(i);for(let i of t)this.copy(i)}drop(){}program(e){return!this.programs.has(e)&&this.hasTurn&&(this.hasTurn=!1,this.load(e)),this.programs.get(e)}async load(e){this.programs.set(e,null);let{default:n}=await i_[e]();this.programs.set(e,new ke(this.gl,n))}grow(e,n){let{canvas:t}=this;t.width<e&&(t.width=e),t.height<n&&(t.height=n)}pad(e,n){let t=`${e}${n}`,o=this.pads.get(t)??c_(this.gl,e,n);return this.pads.set(t,o),o}draw(e){e.isFinished?this.finishTile(e):this.paintBody(e.actor,e.size,e.x,e.y)}finishTile({actor:e,px:n,x:t,y:o}){let{gl:a}=this,i=be(e.id,n),r=this.pad(i,e.id==="plush");a.bindFramebuffer(a.FRAMEBUFFER,r.frame),e.id==="plush"&&a.clearBufferfv(a.DEPTH,0,f_),this.paintBody(e,i,0,0),a.bindFramebuffer(a.FRAMEBUFFER,null),a.viewport(t,o,n,n),a.bindTexture(a.TEXTURE_2D,r.picture),this.finish.write(we(Fn(e,n,[t,o]))),this.fill("finish")}paintBody(e,n,t,o){this.gl.viewport(t,o,n,n),this.orb.write(we(Dn(e,n,[t,o]))),e.lobes&&this.cloud(e),e.id==="plush"?this.plush(e,n):this.fill(e.id)}fill(e){this.programs.get(e).use(),this.gl.drawArrays(this.gl.TRIANGLES,0,3)}cloud({lobes:e}){this.hasPuffs||l_(this.gl),this.hasPuffs=!0,this.lobes.write(new Float32Array(e.out))}plush(e,n){let{gl:t}=this;this.coat??=s_(t),t.enable(t.DEPTH_TEST),t.depthFunc(t.LEQUAL),this.fill("plush"),this.hair.write(we(Ln(e,n))),this.programs.get("hair").use(),t.bindVertexArray(this.coat),t.drawArraysInstanced(t.TRIANGLE_STRIP,0,Hn,ge(n)),t.bindVertexArray(null),t.disable(t.DEPTH_TEST)}copy({canvas:e,actor:n,px:t,x:o,y:a,size:i,isFinished:r}){xe(e,t);let c=e.getContext("2d"),{dough:l,x:s}=n.shown,v=t*Ge;c.setTransform(1,0,0,1,0,0),c.clearRect(0,0,t,t),r?c.setTransform(1,0,0,-1,t/2,v):c.setTransform(l.sx,0,0,-l.sy,t/2+s*Ne(n,t),v),c.drawImage(this.canvas,o,this.canvas.height-a-i,i,i,-t/2,v-t,t,t)}};var v_=async()=>new ze;var S=class{canvas=document.createElement("canvas");context;constructor(e,n){this.canvas.width=this.canvas.height=e,this.context=this.canvas.getContext("2d",n)}},Y=class{constructor(e,n=t=>t){this.size=e;this.colorOf=n;this.image=new ImageData(e,e)}size;colorOf;image;put(e,n,t,o=255){e<0||n<0||e>=this.size||n>=this.size||this.image.data.set([...this.colorOf(t),o],(n*this.size+e)*4)}each(e){for(let n=0;n<this.size;n++)for(let t=0;t<this.size;t++)e(t,n)}drawOn({canvas:e,context:n}){n.clearRect(0,0,e.width,e.height),n.putImageData(this.image,0,0)}};var St=M/12,Ue=(_,e,n,t)=>1+Math.max(_-n,e-t),p_=(_,e,n,t,o)=>Math.min(Ue(Math.abs(_-n),e,t,o),Ue(Math.abs(e-n),_,t,o)),X=class{constructor({shown:e,form:n},t,o){this.size=t;this.radius=o;let{dough:a}=e;this.s=e,this.lean=Math.abs(e.lean)*o<1.2?0:e.lean,this.lift=Math.round(e.y*o),this.isCube=n.x>.5,this.rx=Math.round(o*e.sx*a.sx),this.ry=Math.round(o*e.sy*a.sy*2)/2,this.floor=Math.round(t/2+o*a.sy)-.5}size;radius;s;lean;isCube;rx;ry;lift;floor;get shadow(){return Math.round(this.rx*.72-this.lift*.4)}at(e,n){let t=(this.floor-this.lift-n)/this.ry-1;return{x:(e-(this.size-1)/2-Math.round(this.lean*(t+1)*this.radius))/this.rx,y:t}}reach(e,n){let{x:t,y:o}=this.at(e,n),{gear:a}=this.s,i=this.isCube?(t**6+o**6)**(1/6)*1.08:Math.hypot(t,o);return P(i,this.gear(t,o),a)}isSolid(e,n){return this.reach(e,n)<=1.005}isEdge(e,n){return!this.isSolid(e-1,n)||!this.isSolid(e+1,n)||!this.isSolid(e,n-1)||!this.isSolid(e,n+1)}isUnder(e,n){let{yaw:t,turn:o,gear:a}=this.s,i=Math.sin(t+o)*(1-a);return Math.cos(t+o)<0&&a<.5?!0:this.isCube&&a<.5?n<-.6||e*Math.sign(i)<Math.abs(i)*.9-1.05:Math.hypot(e-i*.55,n-.2)>1.02}isInside(e,n){return this.isSolid(e,n)&&!this.isEdge(e,n)}eye(e){let{s:n,radius:t}=this,[o,a]=e<0?n.look:n.look.slice(2),i=a*n.lid,r=i<.35,c=r?1:Math.max(2,Math.round(.52*t*i)),l=Math.max(2,Math.round(.25*t*o))+(r?1:0),s=Math.sin(n.rolled),v=Math.cos(n.rolled),f=Math.abs(s)<.25?0:s,[p,d]=Math.abs(f)>.71?[c,l]:[l,c],m=Math.sin(n.yaw+n.turn)*.74*this.rx+e*.37*t*Math.max(.5,Math.cos(n.yaw+n.turn)),h=(Math.sin(n.pitch)+Math.sin(n.turn)*.19)*.7*t;return{x:Math.round(this.size/2+m*v+h*f-p/2+this.lean*t),y:Math.round(this.floor+.5-this.lift-this.ry+m*f-h*v-d/2),w:p,h:d}}gear(e,n){let[t,o]=[Math.abs(e),Math.abs(n)],a=Math.round(this.s.cog/St)%2!==0,i=Ue(Math.abs(t-.7),Math.abs(o-.7),.19,.19),r=a?p_(t,o,.44,.19,1.1):Math.min(p_(t,o,0,.21,1.15),i);return Math.min(Math.hypot(e,n)+.14,r)}};var Et=.42,At=null;function Pt(_,e,{size:n,em:t,middle:o}){let{canvas:a,context:i}=At??=new S(64),r=.4*t;return i.setTransform(1,0,0,1,0,0),i.globalCompositeOperation="source-over",i.clearRect(0,0,a.width,a.height),i.setTransform(t,0,0,t,n/2,o),i.fillStyle=Fe(e.kind.dot,e.tint),i.fill(new Path2D(e.shown.dough.path)),i.globalCompositeOperation="source-atop",i.globalAlpha=Et,i.drawImage(_,(n-r)/2,o-r/2,r,r,-.5,-.5,1,1),i.globalAlpha=1,a}function m_(_,[e,n,t],{size:o,em:a,middle:i}){let r=i-.42*a,c=_.createRadialGradient(o/2,r,a*.5,o/2,r,a*.98),l=(s,v,f)=>c.addColorStop(s,`rgba(${v.join()},${(f*e).toFixed(3)})`);l(0,t,0),l(.45,t,.3),l(.8,n,.72),l(1,n,.95),_.globalCompositeOperation="source-atop",_.fillStyle=c,_.fillRect(0,0,o,o),_.globalCompositeOperation="source-over"}function Me(_,e,n,t){let{dough:o,x:a}=n.shown,{size:i,em:r}=t;_.setTransform(1,0,0,1,0,0),_.clearRect(0,0,i,i),o.ball<.5?_.drawImage(Pt(e,n,t),0,0):_.drawImage(e,Math.round(a*r),0)}function qe(_,e){let n=_.getImageData(0,0,e,e);for(let t=3;t<n.data.length;t+=4)n.data[t]=n.data[t]>105?255:0;return n}var u_=64,Ot={body:[104,156,246],light:[178,209,255],low:[66,113,224],line:[27,55,148],glow:[188,216,255],eye:[9,19,66],floor:[30,55,140]},It=[244,128,142],Dt=[255,201,164],Bt=null,Ft=()=>({picture:new S(u_),plate:new S(u_,{willReadFrequently:!0})}),Lt=_=>Object.fromEntries(Object.entries(Ot).map(([e,n])=>[e,B(n,_)]));function Gt(_,e,n){for(let t=-e.shadow;t<e.shadow;t++)_.put(_.size/2+t,Math.round(e.floor+1.5),n,44)}function Nt(_,e,n,t){let{tone:o,gear:a,yaw:i,turn:r}=n.shown,c=o?b(o[0]/.7)*.38:0,l=n.act==="shake"?It:Dt,s=a<.5&&Math.cos(i+r)>0;function v(f,p){let{x:d,y:m}=e.at(f,p);return e.isEdge(f,p)?n.dark?t.glow:t.line:c>.04&&m-d*d*.3<c-1?l:s&&(e.isCube?m>.6:Math.abs(d+.44)+Math.abs(m-.5)<.24)?t.light:e.isUnder(d,m)?t.low:t.body}_.each((f,p)=>{e.isSolid(f,p)&&_.put(f,p,v(f,p))})}function Ct(_,e,{yaw:n,turn:t,w:o},a){if(!(Math.cos(n+t)<=.05||o<=0))for(let i of[e.eye(-1),e.eye(1)])for(let r=i.x;r<i.x+i.w;r++)for(let c=i.y;c<i.y+i.h;c++)e.isInside(r,c)&&_.put(r,c,a)}function Ut({data:_,width:e}){let n=[],t=!1;for(let o=0;o<e;o++){let a=Array.from({length:e},(i,r)=>r).filter(i=>_[(i*e+o)*4+3]>0);a.length&&!t&&n.push({height:0,cells:0}),t=a.length>0;for(let i of a)n[n.length-1].height+=i,n[n.length-1].cells++}return n}function Wt(_,e){let{data:n,width:t}=_,o=Ut(_);if(o.length!==3)return;let a=n.findIndex((c,l)=>l%4===3&&c>0)-3,i=[...n.slice(a,a+4)],r=Math.round((t-e)/2);n.fill(0),o.forEach(({height:c,cells:l},s)=>{let v=r+(s-1)*(e+Math.max(1,e-1)),f=Math.round(c/l-(e-1)/2);for(let p=0;p<e;p++)for(let d=0;d<e;d++)n.set(i,((f+d)*t+v+p)*4)})}function d_(_,e,n){let{picture:t,plate:o}=Bt??=Ft(),{dough:a}=e.shown,i=Math.max(1,Math.round(n/28.5)),r=Math.round(n*.56/i/2),c=2*Math.ceil(n/i/2),l=Lt(e.tint),s=new X(e,c,r),v=new Y(c);if(Gt(v,s,l.floor),Nt(v,s,e,l),Ct(v,s,e.shown,l.eye),v.drawOn(t),Me(o.context,t.canvas,e,{size:c,em:r*2,middle:c/2}),a.ball<.5){let d=qe(o.context,c);a.ball<.02&&Wt(d,Math.ceil(r*.3)),o.context.putImageData(d,0,0)}let f=i*c,p=Math.round((n-f)/2);_.clearRect(0,0,n,n),_.imageSmoothingEnabled=!1,_.drawImage(o.canvas,0,0,c,c,p,p,f,f)}var q=40,Yt=12,Xt=[0,8,2,10,12,4,14,6,3,11,1,9,15,7,13,5],Vt=[[52,98,218],[88,140,240],[138,182,251],[188,216,255],[230,242,255]],Kt=[22,45,130],$t=[30,55,140],jt=[190,218,255],Jt=[225,238,255],Zt=[12,22,74],h_={size:q,em:24,middle:20},Qt=null,e0=()=>({picture:new S(q),art:new S(q,{willReadFrequently:!0})});function n0({tint:_}){let e=new Map;return n=>{let t=e.get(n)??B(n,_);return e.set(n,t),t}}var _0=(_,e)=>.24-_*.34+e*.42+Math.sqrt(Math.max(0,1-_*_-e*e))*.46;function t0(_,e){return e>.62?.98:_>.64||e<-.66?0:.5}function o0(_,e,n){let t=u(n)*4+(Xt[e%4*4+_%4]/16-.5)*.6;return Vt[u(Math.round(t),0,4)]}function a0(_,{shadow:e,floor:n}){for(let t=0;t<2;t++)for(let o=t*2-e;o<e-t*2;o++)_.put(q/2+o,Math.round(n+1.5)+t,$t,56)}function i0(_,e,{shown:n,dark:t}){let o=e.isCube&&n.gear<.5?t0:_0;_.each((a,i)=>{if(!e.isSolid(a,i))return;let{x:r,y:c}=e.at(a,i),l=o(r,c)+n.pulse*.2;_.put(a,i,e.isEdge(a,i)?t?jt:Kt:o0(a,i,l))})}function r0(_,e,{yaw:n,turn:t,w:o}){if(!(Math.cos(n+t)<=.05||o<=0))for(let a of[e.eye(-1),e.eye(1)])for(let i=0;i<a.w;i++)for(let r=0;r<a.h;r++)e.isInside(a.x+i,a.y+r)&&_.put(a.x+i,a.y+r,i===0&&r===0&&a.h>2?Jt:Zt)}function g_(_,e,n){let{picture:t,art:o}=Qt??=e0(),{tone:a,dough:i}=e.shown,r=new X(e,q,Yt),c=new Y(q,n0(e));a0(c,r),i0(c,r,e),r0(c,r,e.shown),c.drawOn(t),Me(o.context,t.canvas,e,h_),a&&m_(o.context,a,h_),i.ball<.5&&o.context.putImageData(qe(o.context,q),0,0);let s=(n<q?n/q:Math.floor(n/q))*q,v=(n-s)/2;_.clearRect(0,0,n,n),_.imageSmoothingEnabled=n<q,_.imageSmoothingQuality="high",_.drawImage(o.canvas,0,0,q,q,v,v,s,s)}var c0={pixel:g_,"pixel-flat":d_},l0=()=>matchMedia("(pointer: coarse)").matches,We=()=>l0()?1.25:u(devicePixelRatio,1.6,2),b_=1/60,s0=.036,x_=60,f0=.8,Ye=class{half=!1;tick=0;quality=We();last=0;late=0;usual=b_;fastest=1;calm=0;patience=5;next(e){let n=(e-this.last)/1e3;return this.last=e,this.tick++,n>.004&&(this.fastest=Math.min(this.fastest,n)),this.late+=((n>this.usual*1.45?1:0)-this.late)*.05,this.tick%x_===0&&this.review(),u(n,0,.05)}review(){this.usual=u(this.fastest,b_,s0),this.fastest=1,!(this.tick<=x_*2)&&(this.calm=this.late<.05?this.calm+1:0,this.late>.4?this.ease():this.calm>=this.patience&&this.restore())}ease(){this.half&&(this.quality=Math.max(f0,this.quality*.86)),this.half=!0,this.patience=Math.min(60,this.patience*2)}restore(){this.calm=0,this.quality<We()?this.quality=Math.min(We(),this.quality/.86):this.half=!1}pixels({css:e,actor:n}){let t=e<120,o=n.id==="cloud"&&!t?e<300?.72:.64:1;return Math.round(e*(t?devicePixelRatio*1.5:this.quality)*o)}},Xe=class{tiles=new Set;pace=new Ye;painter=null;opening=!1;leave=null;add(e){this.tiles.add(e)}remove(e){this.tiles.delete(e),this.painter?.drop(e.canvas),this.watch()}watch(){[...this.tiles].some(e=>e.seen)?this.leave??=kn(e=>this.frame(e)):(this.leave?.(),this.leave=null)}frame(e){let n=this.pace.next(e),t=[],o=0,a=this.ready();a?.begin();for(let i of this.tiles){if(!i.seen||i.still&&i.drawn)continue;o++;let r=i.actor.step(i.still?.001:n,i.still?null:()=>i.canvas.getBoundingClientRect());if(i.drawn&&(!r||this.skips(i,o)))continue;let c=c0[i.actor.id];c?this.paintFlat(i,c):a?.ready(i.actor.id)&&(t.push({canvas:i.canvas,actor:i.actor,px:this.pace.pixels(i)}),i.drawn=!0)}t.length&&a.paint(t)}skips(e,n){return this.pace.half&&e.css<300&&!e.actor.kind.fps&&(this.pace.tick+n)%2===1}ready(){return this.painter&&!this.painter.lost?this.painter:(this.opening||this.open(),null)}async open(){this.opening=!0;try{this.painter=await v_(),this.opening=!1}catch(e){console.error(e)}}paintFlat(e,n){let t=Math.round(e.css*Math.min(3,devicePixelRatio));xe(e.canvas,t),n(e.canvas.getContext("2d"),e.actor,t),e.drawn=!0}},v0=null;function p0(_,e,n,t){let o=new de(e,n<50,t),a={canvas:_,actor:o,css:n,still:Mn(),seen:!1,drawn:!1},i=v0??=new Xe,r=zn(_,c=>{a.seen=c,i.watch()});return o.soften=u((200-n)/110),i.add(a),{play(c){if(o.act=c,a.drawn=!1,a.still)for(let l=0;l<50;l++)o.step(.03,null)},paint(c,l){o.tint=c,o.dark=l,a.drawn=!1},poke(c){o.poke(c)},stop(){i.remove(a),r()}}}var y_={idle:{label:"Idle",loop:["idle"]},thinking:{label:"Thinking\u2026",intro:"spin",loop:["ponder"]},working:{label:"Working\u2026",loop:["gear"]},spinning:{label:"Looking into it\u2026",loop:["whirl"]},twirling:{label:"Looking into it\u2026",loop:["twirl"]},checking:{label:"Working through the list\u2026",loop:["tick"]},typing:{label:"Typing\u2026",loop:["dots"]},asking:{label:"Asking a question\u2026",loop:["wonder","stamp"]},surprised:{label:"Found something\u2026",loop:["surprise"]},waiting:{label:"Waiting for your answer\u2026",loop:["down"]},sleepy:{label:"Waiting\u2026",loop:["sleep"]},error:{label:"Something went wrong",loop:["shake"]},reading:{label:"Reading\u2026",loop:["read"]},rolling:{label:"Thinking\u2026",loop:["roll"]},watching:{label:"Watching\u2026",loop:["watch"]}},ra=Object.keys(y_);export{L as FRAME,y_ as MOODS,H_ as formOf,p0 as mountCanvas,it as tintAt,Fe as tintHex};
