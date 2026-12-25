// Nebulosa y estrellas: no cambian, así que se pintan una vez en una textura.
uniform vec2 uTam;
in vec2 vUv;
out vec4 sale;

vec3 estrellas(vec2 p, float celda, float cuantas, float semilla) {
  vec2 c = floor(p / celda);
  float azar = hash(vec3(c, semilla));
  if (azar > cuantas) return vec3(0.0);
  vec2 sitio = (c + 0.2 + 0.6 * vec2(hash(vec3(c, semilla + 1.0)), hash(vec3(c, semilla + 2.0)))) * celda;
  float fuerza = pow(hash(vec3(c, semilla + 3.0)), 3.0);
  float d = length(p - sitio);
  vec3 tono = mix(vec3(0.72, 0.8, 1.0), vec3(1.0, 0.86, 0.68), hash(vec3(c, semilla + 4.0)));
  return tono * (exp(-d * d * 1.3) * (0.25 + 0.75 * fuerza) + 0.22 * fuerza * fuerza * exp(-d * 0.55));
}

void main() {
  vec2 q = (vUv - 0.5) * vec2(uTam.x / uTam.y, 1.0);
  vec3 d = normalize(vec3(q.x * 0.55 + 0.4, q.y * 0.6 + q.x * 0.14, -0.8));
  float banda = exp(-d.y * d.y * 9.0);
  float densidad = smoothstep(0.42, 1.05, fbm(d * 2.4 + 3.0) * 0.8 + banda * 0.5 + fbm(d * 6.5 + 11.0) * 0.22);
  vec3 color = mix(vec3(0.035, 0.06, 0.26), vec3(0.24, 0.07, 0.36), smoothstep(0.32, 0.68, fbm(d * 1.3 + 20.0)));
  color = mix(color, vec3(0.02, 0.24, 0.3), smoothstep(0.5, 0.82, fbm(d * 1.8 - 7.0)) * 0.75);
  color = mix(color, vec3(0.36, 0.08, 0.2), smoothstep(0.62, 0.9, fbm(d * 2.2 + 40.0)) * 0.5 * banda);
  float polvo = smoothstep(0.48, 0.74, fbm(d * 4.6 + 60.0)) * banda;
  color = vec3(0.0015, 0.003, 0.011) + vec3(0.004, 0.006, 0.022) * banda
    + color * pow(densidad, 2.6) * (0.10 + 0.42 * banda) * (1.0 - 0.7 * polvo);
  vec2 px = vUv * uTam;
  color += estrellas(px, 26.0, 0.32, 1.0) * 0.5 + estrellas(px, 61.0, 0.3, 9.0);
  sale = vec4(pow(clamp(color, 0.0, 1.0), vec3(1.0 / 2.2)), 1.0);
}
