// La bóveda celeste en un solo sombreador: por cada píxel se lanza un rayo y se mira qué toca. Los colores y el relieve
// son los de `managents/web/escena.js`; las cuentas van en lineal y al final pasan a lo que se ve.
uniform vec2 uTam;
uniform vec2 uCentro;
uniform float uFoco;
uniform vec3 uOjo, uFrente, uDerecha, uArriba;
uniform float uTiempo;
uniform vec3 uAstro;
uniform float uUmbral;
uniform int uCuantos;
uniform vec4 uSitio[16];   // centro y radio
uniform vec4 uRastro[16];  // ángulo, radio de su órbita, largo de la estela y realce
uniform vec4 uClase[16];   // tipo, semilla, abierta y nada
uniform vec3 uA[16];
uniform vec3 uB[16];
uniform vec3 uC[16];
uniform sampler2D uCielo;
uniform vec3 uFondo;
in vec2 vUv;
out vec4 sale;

const float TAU = 6.28318530718;

vec3 superficie(int i, vec3 p, vec3 n, vec3 donde, vec3 vista) {
  vec3 a = uA[i], b = uB[i], c = uC[i], s = p + uClase[i].y, base;
  if (uClase[i].x < 0.5) {
    float turbulencia = fbm(s * 2.2 + vec3(0.0, 0.0, uTiempo * 0.015));
    float bandas = sin(p.y * 10.0 + turbulencia * 5.0) * 0.5 + 0.5;
    float v = mix(bandas, fbm(vec3(s.x * 2.6, s.y * 15.0, s.z * 2.6)), 0.38);
    base = mix(a, b, smoothstep(0.15, 0.7, v));
    base = mix(base, c, smoothstep(0.68, 0.95, v) * 0.85);
  } else if (uClase[i].x < 1.5) {
    float relieve = fbm(s * 2.5);
    base = mix(mix(a * 0.6, a * 1.25, fbm(s * 7.0)), mix(b, c, smoothstep(0.52, 0.8, relieve)), smoothstep(0.47, 0.53, relieve));
    base = mix(base, vec3(0.96), smoothstep(0.52, 0.76, fbm(s * 3.6 + vec3(uTiempo * 0.02, 0.0, 0.0))) * 0.6);
  } else {
    base = mix(c, b, smoothstep(0.0, 0.45, abs(fbm(s * 3.2) - 0.5) * 2.0));
    base = mix(base, a, smoothstep(0.5, 0.85, fbm(s * 8.5)) * 0.65);
  }
  float dia = smoothstep(-0.2, 0.7, dot(n, normalize(-donde)));
  float limbo = pow(1.0 - max(dot(n, -vista), 0.0), 2.6);
  return base * (0.16 + 1.2 * dia) * mix(vec3(1.0), uAstro, 0.22) + b * limbo * (0.45 + 1.1 * dia) + base * uRastro[i].w;
}

vec3 sol(vec3 p, vec3 n, vec3 vista) {
  float t = uTiempo * 0.09;
  float grande = fbm(p * 3.0 + vec3(t, -t * 0.6, t * 0.4));
  float fino = fbm(p * 9.5 + vec3(-t * 1.6, t, 0.0));
  float celdas = smoothstep(0.3, 0.8, grande * 0.62 + fino * 0.5);
  vec3 color = mix(uAstro * vec3(0.8, 0.42, 0.3), mix(uAstro, vec3(1.0, 0.86, 0.34), 0.6), celdas) * (0.8 + 0.75 * celdas);
  return color * mix(vec3(0.78, 0.52, 0.38), vec3(1.0), pow(max(dot(n, -vista), 0.0), 0.55)) * 1.5;
}

// Lo que brilla sobre el plano de las órbitas: el umbral, con su polvo, y las estelas.
vec3 plano(vec3 q, float pixel) {
  float r = length(q.xz);
  float angulo = atan(q.z, q.x);
  float d = abs(r - uUmbral);
  float grueso = max(0.045, pixel);
  vec3 oro = vec3(0.89, 0.53, 0.076);
  float hilo = smoothstep(grueso, 0.0, d) * min(1.0, 0.045 / pixel + 0.25);
  float polvo = pow(noise(vec3((angulo + uTiempo * 0.006) * 34.0, r * 3.4, 4.0)), 5.0) * exp(-d * d * 14.0);
  vec3 luz = oro * (hilo * 0.5 + polvo * 0.8 + 0.03 * exp(-d * 1.5));
  luz += vec3(1.0, 0.147, 0.068) * 0.012 * smoothstep(uUmbral, uUmbral + 2.0, r) * smoothstep(15.5, 13.0, r);
  for (int i = 0; i < uCuantos; i++) {
    float s = mod(uRastro[i].x - angulo, TAU) / uRastro[i].z;
    if (s > 1.0) continue;
    float ancho = uSitio[i].w * 0.95 * pow(1.0 - s, 0.6) + pixel;
    float lado = (r - uRastro[i].y) / ancho;
    if (abs(lado) > 1.6) continue;
    float hebras = noise(vec3(lado * 3.0 + uClase[i].y, s * 9.0 + uTiempo * 0.14, uClase[i].y * 1.7));
    float velo = exp(-lado * lado * 2.6) * smoothstep(s * 0.55 - 0.2, s * 0.55 + 0.45, hebras);
    float brillo = pow(1.0 - s, 1.7) * (0.55 * velo + 0.7 * exp(-lado * lado * 26.0) * (1.0 - s));
    vec3 color = mix(mix(uC[i], uB[i], smoothstep(0.0, 0.25, s)), vec3(0.2, 0.09, 0.62), smoothstep(0.3, 1.0, s) * 0.7);
    luz += color * brillo * 1.15;
  }
  return luz;
}

void main() {
  vec2 px = vUv * uTam;
  vec3 vista = normalize(uFrente * uFoco + uDerecha * (px.x - uCentro.x) + uArriba * (px.y - uCentro.y));
  // A la izquierda va texto: ahí el cielo es más oscuro.
  vec3 color = pow(texture(uCielo, vUv).rgb, vec3(2.2)) * mix(0.3, 1.0, smoothstep(0.15, 0.7, vUv.x));

  // La esfera más cercana; -1 es el sol. El borde se funde a lo ancho de un píxel.
  float cerca = 1e9, tapa = 0.0;
  vec3 delCuerpo = vec3(0.0), resplandor = vec3(0.0);
  for (int i = -1; i < uCuantos; i++) {
    vec4 cuerpo = i < 0 ? vec4(0.0, 0.0, 0.0, 1.55) : uSitio[i];
    vec3 hasta = cuerpo.xyz - uOjo;
    float medio = dot(hasta, vista);
    float paso = sqrt(max(dot(hasta, hasta) - medio * medio, 0.0));
    float pixel = medio / uFoco;
    if (i < 0) {
      float d = max(paso - 1.55, 0.0);
      resplandor += mix(mix(uAstro, vec3(1.0, 0.86, 0.34), 0.5), uAstro, smoothstep(0.0, 0.5, d)) * (0.55 * exp(-d * 4.0) + 0.13 * exp(-d * 0.9));
    } else {
      float d = max(paso - cuerpo.w, 0.0) / cuerpo.w;
      resplandor += uB[i] * (0.32 + uRastro[i].w) * exp(-d * 5.0);
      resplandor += vec3(0.107, 0.578, 0.479) * uClase[i].z * smoothstep(0.16 + pixel / cuerpo.w, 0.0, abs(d - 0.75));
    }
    if (paso > cuerpo.w + pixel || medio > cerca) continue;
    float t = medio - sqrt(max(cuerpo.w * cuerpo.w - paso * paso, 0.0));
    vec3 donde = uOjo + vista * t;
    vec3 n = normalize(donde - cuerpo.xyz);
    cerca = medio;
    tapa = smoothstep(cuerpo.w + 0.5 * pixel, cuerpo.w - 0.5 * pixel, paso);
    if (i < 0) delCuerpo = sol(n, n, vista);
    else {
      float giro = uTiempo * 0.05 + uClase[i].y;
      vec3 p = vec3(n.x * cos(giro) - n.z * sin(giro), n.y, n.x * sin(giro) + n.z * cos(giro));
      delCuerpo = superficie(i, p, n, donde, vista);
    }
  }
  float t = -uOjo.y / vista.y;
  vec3 delPlano = vec3(0.0);
  if (t > 0.0) {
    vec3 q = uOjo + vista * t;
    if (dot(q.xz, q.xz) < 260.0) delPlano = plano(q, t / uFoco / abs(vista.y));
  }
  color += resplandor;
  if (t > cerca) color += delPlano;
  color = mix(color, delCuerpo + resplandor * 0.25, tapa);
  if (t <= cerca) color += delPlano;

  color = clamp(color * (2.51 * color + 0.03) / (color * (2.43 * color + 0.59) + 0.14), 0.0, 1.0);
  color = pow(color, vec3(1.0 / 2.2));
  // Por abajo se funde con la ventana: el cielo no es una caja.
  sale = vec4(mix(uFondo, color, smoothstep(0.0, 0.34, vUv.y)), 1.0);
}
