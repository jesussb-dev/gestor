// Los sombreadores de la escena. Los colores, el relieve y las medidas son los de `managents/web/escena.js`: si allí cambia
// algo, aquí también. Cada trozo empieza en su raya `//#` (los separa `escena.rs`); las cuentas van en lineal.
//# comun
uniform vec2 uTam;     // el lienzo, en píxeles
uniform vec2 uCentro;  // dónde cae el astro
uniform float uFoco;
uniform vec3 uOjo, uFrente, uDerecha, uArriba;
uniform float uTiempo;
const float TAU = 6.28318530718;

vec4 enPantalla(vec3 punto) {
  vec3 v = punto - uOjo;
  float fondo = dot(v, uFrente);
  vec2 px = uCentro + uFoco * vec2(dot(v, uDerecha), dot(v, uArriba)) / fondo;
  return vec4((px / uTam * 2.0 - 1.0) * fondo, 0.0, fondo);
}
//# revelar
// De lineal a lo que se ve, con el mismo tono de película que three.js.
vec3 revelar(vec3 c) {
  c = mat3(0.59719, 0.07600, 0.02840, 0.35458, 0.90834, 0.13383, 0.04823, 0.01566, 0.83777) * (c / 0.6);
  c = (c * (c + 0.0245786) - 0.000090537) / (c * (0.983729 * c + 0.4329510) + 0.238081);
  c = clamp(mat3(1.60475, -0.10208, -0.00327, -0.53108, 1.10813, -0.07276, -0.07367, -0.00605, 1.07602) * c, 0.0, 1.0);
  return mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
}
//# rayo
vec3 rayo() {
  return normalize(uFrente * uFoco + uDerecha * (gl_FragCoord.x - uCentro.x) + uArriba * (gl_FragCoord.y - uCentro.y));
}
//# todo.vert
void main() { gl_Position = vec4(vec2((gl_VertexID << 1) & 2, gl_VertexID & 2) * 2.0 - 1.0, 0.0, 1.0); }
//# nebulosa.frag
// La cúpula entera, desenrollada. No cambia: se pinta una vez.
out vec4 sale;
void main() {
  float phi = gl_FragCoord.x / LADO * TAU;
  float theta = (1.0 - gl_FragCoord.y / (LADO * 0.5)) * TAU * 0.5;
  vec3 d = vec3(-cos(phi) * sin(theta), cos(theta), sin(phi) * sin(theta));
  float banda = exp(-d.y * d.y * 7.0);
  float densidad = smoothstep(0.42, 1.05, fbm(d * 2.4 + 3.0) * 0.8 + banda * 0.5 + fbm(d * 6.5 + 11.0) * 0.22);
  vec3 color = mix(vec3(0.035, 0.06, 0.26), vec3(0.24, 0.07, 0.36), smoothstep(0.32, 0.68, fbm(d * 1.3 + 20.0)));
  color = mix(color, vec3(0.02, 0.24, 0.3), smoothstep(0.5, 0.82, fbm(d * 1.8 - 7.0)) * 0.75);
  color = mix(color, vec3(0.36, 0.08, 0.2), smoothstep(0.62, 0.9, fbm(d * 2.2 + 40.0)) * 0.5 * banda);
  float polvo = smoothstep(0.48, 0.74, fbm(d * 4.6 + 60.0)) * banda;
  color = vec3(0.0015, 0.003, 0.011) + vec3(0.004, 0.006, 0.022) * banda
    + color * densidad * densidad * (0.34 + 0.62 * banda) * (1.0 - 0.7 * polvo);
  sale = vec4(pow(color, vec3(1.0 / 2.2)), 1.0);
}
//# fondo.frag
// El cielo, el astro y lo que brilla sobre el plano de las órbitas. Deja en alfa dónde NO está el astro: lo que se pinta
// después (planetas, estelas, polvo y estrellas) lo multiplica por ella para quedar detrás de lo sólido.
uniform sampler2D uCielo;
uniform mat3 uGiroDelCielo;
uniform vec3 uAstro;
uniform float uUmbral, uMaximo, uAviso;  // los radios del umbral y del borde, y cuántos umbrales caben
uniform vec2 uOrbitas[ORBITAS];          // radio y fuerza
uniform int uCuantas;
out vec4 sale;
const float SOL = 1.2;

vec3 superficieDelAstro(vec3 n, vec3 vista) {
  float giro = uTiempo * 0.03, t = uTiempo * 0.09;
  vec3 p = vec3(n.x * cos(giro) - n.z * sin(giro), n.y, n.x * sin(giro) + n.z * cos(giro));
  float grande = fbm(p * 3.0 + vec3(t, -t * 0.6, t * 0.4));
  float fino = fbm(p * 9.5 + vec3(-t * 1.6, t, 0.0));
  float celdas = smoothstep(0.3, 0.8, grande * 0.62 + fino * 0.5);
  vec3 color = mix(uAstro * vec3(0.8, 0.42, 0.3), mix(uAstro, vec3(1.0, 0.86, 0.34), 0.6), celdas) * (0.8 + 0.75 * celdas);
  return color * mix(vec3(0.78, 0.52, 0.38), vec3(1.0), pow(max(dot(n, -vista), 0.0), 0.55));
}

// Cuánto de un aro de ese radio y ese grosor cae en el píxel.
float aro(float r, float radio, float grosor, float pixel) {
  float d = abs(r - radio);
  return clamp((d + grosor * 0.5) / pixel + 0.5, 0.0, 1.0) - clamp((d - grosor * 0.5) / pixel + 0.5, 0.0, 1.0);
}

void main() {
  vec3 vista = rayo();
  vec3 lejos = normalize(uOjo + vista * 900.0) * uGiroDelCielo; // por la izquierda: es la inversa
  vec2 uv = vec2(fract(atan(lejos.z, -lejos.x) / TAU), 1.0 - acos(clamp(lejos.y, -1.0, 1.0)) / TAU * 2.0);
  vec3 color = pow(textureLod(uCielo, uv, 0.0).rgb, vec3(2.2));

  // Un grano mínimo, para que un degradado tan oscuro no haga escalones.
  float grano = (fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453) - 0.5) / 255.0;
  if (uUmbral == 0.0) { // sin hueco para el sistema, solo el cielo
    sale = vec4(revelar(color) + grano, 1.0);
    return;
  }

  float t = -uOjo.y / vista.y;
  vec3 q = uOjo + vista * t;
  float r = length(q.xz), pixel = max(fwidth(r), 0.0001);
  if (t > 0.0 && r < uMaximo + 3.0) {
    vec3 oro = vec3(0.887, 0.533, 0.076), delPlano = vec3(0.0);
    delPlano += oro * (1.5 * aro(r, uUmbral, 0.045, pixel) + 0.03 * aro(r, uUmbral, 1.1, pixel));
    float borde = uMaximo + 1.4;
    delPlano += vec3(1.0, 0.147, 0.068) * 0.018 * aro(r, (uUmbral + borde) * 0.5, borde - uUmbral, pixel);
    for (float n = 2.0; n <= uAviso; n++) {
      delPlano += vec3(0.42, 0.503, 1.0) * 0.22 * aro(r, 3.9 + sqrt(n / uAviso) * (uMaximo - 3.9), 0.03, pixel);
    }
    for (int i = 0; i < uCuantas; i++) delPlano += vec3(0.468, 0.539, 1.0) * uOrbitas[i].y * aro(r, uOrbitas[i].x, 0.028, pixel);
    color += delPlano;
  }

  float medio = dot(-uOjo, vista);
  float paso = sqrt(max(dot(uOjo, uOjo) - medio * medio, 0.0));
  float d = max(paso - SOL, 0.0);
  float corona = (0.55 * exp(-d * 5.0) + 0.08 * exp(-d * 1.3)) * (1.0 + 0.04 * sin(uTiempo * 0.8)) * smoothstep(4.0, 3.2, paso);
  color += mix(mix(uAstro, vec3(1.0, 0.86, 0.34), 0.5), uAstro, smoothstep(0.0, 0.5, d)) * (corona + 0.10 * exp(-d * 0.9));
  float tapa = 0.0;
  if (medio > 0.0 && paso < SOL + medio / uFoco) {
    vec3 n = normalize(uOjo + vista * (medio - sqrt(max(SOL * SOL - paso * paso, 0.0))));
    tapa = clamp((SOL - paso) * uFoco / medio + 0.5, 0.0, 1.0);
    color = mix(color, superficieDelAstro(n, vista) * 1.15, tapa);
  }
  sale = vec4(revelar(color) + grano, 1.0 - tapa);
}
//# planeta.vert
uniform vec4 uSitio;     // centro y radio
uniform float uAbarca;   // hasta dónde llega lo que lo rodea, en radios
void main() {
  vec4 c = enPantalla(uSitio.xyz);
  vec2 esquina = vec2(gl_VertexID & 1, gl_VertexID >> 1) * 2.0 - 1.0;
  gl_Position = vec4(c.xy + esquina * uSitio.w * uAbarca * 1.1 * uFoco / uTam * 2.0, 0.0, c.w);
}
//# planeta.frag
uniform vec4 uSitio;
uniform vec4 uGiro;      // inclinación en x y en z, vuelta sobre sí mismo y si lleva anillos
uniform vec4 uClase;     // tipo (gaseoso, rocoso, helado), semilla, si está abierta en el panel y cuánto se realza
uniform vec3 uA, uB, uC, uAstro;
uniform float uAtenuado; // cuánto se apaga porque no es de los que se buscan
out vec4 sale;

vec3 superficie(vec3 p) {
  vec3 s = p + uClase.y, base;
  if (uClase.x < 0.5) {
    float turbulencia = fbm(s * 2.2 + vec3(0.0, 0.0, uTiempo * 0.015));
    float bandas = sin(p.y * 10.0 + turbulencia * 5.0) * 0.5 + 0.5;
    float v = mix(bandas, fbm(vec3(s.x * 2.6, s.y * 15.0, s.z * 2.6)), 0.38);
    base = mix(mix(uA, uB, smoothstep(0.15, 0.7, v)), uC, smoothstep(0.68, 0.95, v) * 0.85);
    return mix(base, uC, smoothstep(0.3, 0.02, distance(p, normalize(vec3(0.62, -0.28, 0.73)))) * 0.75);
  }
  if (uClase.x < 1.5) {
    float relieve = fbm(s * 2.5);
    vec3 mar = mix(uA * 0.6, uA * 1.25, fbm(s * 7.0)), tierra = mix(uB, uC, smoothstep(0.52, 0.8, relieve));
    base = mix(mar, tierra, smoothstep(0.47, 0.53, relieve));
    return mix(base, vec3(0.96), smoothstep(0.52, 0.76, fbm(s * 3.6 + vec3(uTiempo * 0.02, 0.0, 0.0))) * 0.6);
  }
  base = mix(uC, uB, smoothstep(0.0, 0.45, abs(fbm(s * 3.2) - 0.5) * 2.0));
  return mix(base, uA, smoothstep(0.5, 0.85, fbm(s * 8.5)) * 0.65);
}

vec4 encima(vec4 fondo, vec3 color, float alfa) { return vec4(color * alfa, alfa) + fondo * (1.0 - alfa); }

void main() {
  vec3 vista = rayo(), hasta = uSitio.xyz - uOjo;
  float medio = dot(hasta, vista), radio = uSitio.w;
  float paso = sqrt(max(dot(hasta, hasta) - medio * medio, 0.0)) / radio;
  // Lo que queda detrás del astro no se pinta.
  float alSol = dot(-uOjo, vista);
  if (alSol < medio && dot(uOjo, uOjo) - alSol * alSol < 1.44) discard;

  float fuera = max(paso, 1.0) / 1.17;
  float aire = pow(clamp(sqrt(max(1.0 - fuera * fuera, 0.0)) / 0.5, 0.0, 1.0), 4.4) * 1.08;
  vec3 brillo = uB * aire * (1.0 + 1.06 * uClase.w) * (1.0 - 0.85 * uAtenuado);
  float h = (paso - 1.196) / 1.104; // el halo de una sesión abierta
  float halo = h < 0.45 ? 2.0 * h : h < 0.62 ? mix(0.9, 0.25, (h - 0.45) / 0.17) : 0.25 * (1.0 - h) / 0.38;
  brillo += vec3(0.107, 0.578, 0.479) * 1.5 * uClase.z * clamp(halo, 0.0, 1.0) * (1.0 - 0.8 * uAtenuado);
  vec4 total = vec4(revelar(brillo), 0.0);

  vec2 cx = vec2(cos(uGiro.x), sin(uGiro.x)), cz = vec2(cos(uGiro.y), sin(uGiro.y));
  float t = medio - sqrt(max(1.0 - paso * paso, 0.0)) * radio;
  vec4 anillos = vec4(0.0);
  bool delante = true;
  if (uGiro.w > 0.5) {
    vec3 eje = vec3(-cz.y, cz.x * cx.x, cz.x * cx.y);
    float corta = dot(hasta, eje) / dot(vista, eje);
    float r = length(vista * corta - hasta) / radio, u = (r - 1.5) / 0.95;
    float bandas = 0.6 * noise(vec3(r * 20.0, uClase.y, 0.0)) + 0.4 * noise(vec3(r * 57.0, uClase.y * 2.0, 1.0));
    float a = smoothstep(0.0, 0.07, u) * smoothstep(1.0, 0.9, u) * smoothstep(0.025, 0.06, abs(u - 0.58)) * (0.3 + 0.7 * bandas) * (1.0 - 0.85 * uAtenuado);
    anillos = vec4(revelar(mix(uB, uC, bandas) * (0.6 + 0.5 * bandas)), a * 0.9);
    delante = corta < t || paso > 1.0;
  }
  if (!delante) total = encima(total, anillos.rgb, anillos.a);
  float disco = clamp((1.0 - paso) * radio * uFoco / medio + 0.5, 0.0, 1.0);
  if (disco > 0.0) {
    vec3 donde = uOjo + vista * t, n = normalize(donde - uSitio.xyz);
    vec3 p = vec3(n.x, cx.x * n.y + cx.y * n.z, cx.x * n.z - cx.y * n.y);
    p = vec3(cz.x * p.x + cz.y * p.y, cz.x * p.y - cz.y * p.x, p.z);
    p = vec3(cos(uGiro.z) * p.x - sin(uGiro.z) * p.z, p.y, sin(uGiro.z) * p.x + cos(uGiro.z) * p.z);
    float dia = smoothstep(-0.2, 0.7, dot(n, normalize(-donde)));
    float limbo = pow(1.0 - max(dot(n, -vista), 0.0), 2.6);
    vec3 suelo = superficie(p);
    vec3 color = suelo * uClase.w * 0.6 + suelo * (0.16 + 1.2 * dia) * mix(vec3(1.0), uAstro, 0.22) + uB * limbo * (0.45 + 1.1 * dia);
    total = encima(total, revelar(color * (1.0 - 0.82 * uAtenuado)), disco);
  }
  if (delante) total = encima(total, anillos.rgb, anillos.a);
  sale = total;
}
//# estela.vert
// Una cinta que nace detrás del planeta y da siempre la cara a la cámara.
uniform vec4 uCinta;     // ángulo del planeta, radio de su órbita, arco y media anchura
out vec2 vCinta;
void main() {
  float s = float(gl_VertexID / 2) / 48.0, lado = float(gl_VertexID & 1) * 2.0 - 1.0;
  float angulo = uCinta.x - s * uCinta.z;
  vec3 centro = vec3(cos(angulo), 0.0, sin(angulo)) * uCinta.y;
  vec3 lateral = normalize(cross(vec3(-sin(angulo), 0.0, cos(angulo)), centro - uOjo));
  vCinta = vec2(s, lado);
  gl_Position = enPantalla(centro + lateral * lado * uCinta.w * pow(1.0 - s, 0.6));
}
//# estela.frag
uniform vec4 uTrazo;     // semilla, tramo que queda dentro del planeta y fuerza
uniform vec3 uA, uB, uC; // cabeza, cuerpo y cola
in vec2 vCinta;
out vec4 sale;
void main() {
  float nace = smoothstep(uTrazo.y * 0.75, uTrazo.y * 1.2, vCinta.x);
  float s = clamp((vCinta.x - uTrazo.y) / (1.0 - uTrazo.y), 0.0, 1.0), lado = abs(vCinta.y);
  float velo = pow(1.0 - lado * lado, 2.0), hilo = exp(-lado * lado * 30.0);
  float hebras = noise(vec3(vCinta.y * 3.0 + uTrazo.x, s * 3.5 - uTiempo * 0.14, uTrazo.x * 1.7));
  float deshecho = smoothstep(s * 0.55 - 0.2, s * 0.55 + 0.45, hebras);
  float brillo = nace * pow(1.0 - s, 1.5) * (0.5 * velo * deshecho + 0.3 * hilo * (1.0 - s));
  vec3 color = mix(mix(uA, uB, smoothstep(0.0, 0.22, s)), uC, smoothstep(0.2, 0.85, s));
  sale = vec4(revelar(color * brillo * uTrazo.z), 1.0);
}
//# polvo.vert
// El cinturón del umbral: la posición sale del ángulo, el radio y el tiempo.
layout(location = 0) in vec4 aSitio;  // ángulo, desvío, altura y tamaño
layout(location = 1) in float aFase;
uniform float uUmbral, uEscala;
out vec3 vColor;
void main() {
  float angulo = aSitio.x + uTiempo * 0.018 * (0.6 + aFase), radio = uUmbral + aSitio.y;
  gl_Position = enPantalla(vec3(cos(angulo) * radio, aSitio.z, sin(angulo) * radio));
  vColor = vec3(0.887, 0.533, 0.076) * 0.5 * (0.55 + 0.45 * sin(uTiempo * (0.8 + aFase * 2.6) + aFase * 51.0));
  gl_PointSize = aSitio.w * uEscala * 48.0 / max(gl_Position.w, 1.0);
}
//# estrella.vert
layout(location = 0) in vec4 aSitio;  // posición en la cúpula y tamaño
layout(location = 1) in vec4 aColor;  // color y fase del parpadeo
uniform mat3 uGiroDelCielo;
uniform float uEscala;
out vec3 vColor;
void main() {
  float parpadeo = 0.74 + 0.26 * sin(uTiempo * (0.5 + aColor.w * 1.9) + aColor.w * 43.0);
  gl_Position = enPantalla(uGiroDelCielo * aSitio.xyz);
  vColor = aColor.rgb * parpadeo;
  gl_PointSize = aSitio.w * uEscala * (0.85 + 0.15 * parpadeo);
}
//# punto.frag
in vec3 vColor;
out vec4 sale;
void main() {
  float a = smoothstep(0.5, 0.0, length(gl_PointCoord - 0.5));
  sale = vec4(revelar(vColor * a * a), 1.0);
}
//# fijacion.vert
uniform vec3 uMedio;     // el centro del planeta, en píxeles del lienzo, y cuántos hay por píxel de la ventana
uniform vec4 uAro;       // radio, giro, onda y destello
void main() {
  vec2 esquina = vec2(gl_VertexID & 1, gl_VertexID >> 1) * 2.0 - 1.0;
  gl_Position = vec4((uMedio.xy + esquina * (uAro.x * 2.4 + 40.0) * uMedio.z) / uTam * 2.0 - 1.0, 0.0, 1.0);
}
//# fijacion.frag
// Aro, cuatro arcos, cuatro puntas y un cerco de rayas, con una onda que sale de vez en cuando.
uniform vec3 uMedio;
uniform vec4 uAro;
uniform float uFuerza;
out vec4 sale;
float banda(float d, float medio) { return 1.0 - smoothstep(medio - 0.6, medio + 0.6, abs(d)); }
void main() {
  vec2 p = (gl_FragCoord.xy - uMedio.xy) / uMedio.z;
  float r = length(p), a = atan(p.y, p.x), radio = uAro.x, cuarto = TAU / 4.0, raya = TAU / 48.0;
  float enArco = abs(mod(a - uAro.y + cuarto * 0.5, cuarto) - cuarto * 0.5);
  float arcos = banda(r - radio - 6.0, 2.4) * (1.0 - smoothstep(0.40, 0.44, enArco));
  float alto = r - (radio - 9.0);
  float puntas = step(0.0, alto) * step(alto, 9.0) * (1.0 - smoothstep(-0.7, 0.7, enArco * r - alto * 0.55));
  float rayas = banda(r - radio - 13.0, 0.8) * step(mod(a + uAro.y * 0.6, raya * 2.0), raya) * 0.7;
  float onda = banda(r - radio * (1.0 + uAro.z * 1.3), 1.2) * (1.0 - uAro.z) * step(0.001, uAro.z);
  float trazo = max(max(max(banda(r - radio, 1.0), arcos), max(puntas, rayas)), onda * 0.8);
  float luz = max(trazo, 0.26 * exp(-abs(r - radio - 3.0) / 6.0));
  float velo = 0.5 * exp(-pow((r - radio - 3.0) / 13.0, 2.0));
  vec3 color = mix(vec3(0.887, 0.533, 0.076), vec3(1.0, 0.95, 0.8), uAro.w * 0.5) * (1.35 + 0.35 * uAro.w) * luz;
  sale = vec4(revelar(color * uFuerza), max(luz, velo) * uFuerza);
}
