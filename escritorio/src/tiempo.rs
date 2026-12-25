//! Fechas y ratos, como los dice la web.

use gtk::glib;

use crate::idioma::{t, t_con};

/// «hoy, 10:42», «ayer», «hace 6 días» o la fecha.
pub fn cuando(iso: &str) -> String {
    let Ok(fecha) = glib::DateTime::from_iso8601(iso, Some(&glib::TimeZone::utc())).and_then(|f| f.to_local()) else {
        return String::new();
    };
    let Ok(ahora) = glib::DateTime::now_local() else { return String::new() };
    let medianoche = |f: &glib::DateTime| {
        let (ano, mes, dia) = f.ymd();
        glib::DateTime::from_local(ano, mes, dia, 0, 0, 0.0)
    };
    let (Ok(hoy), Ok(aquel)) = (medianoche(&ahora), medianoche(&fecha)) else { return String::new() };
    // Redondeado: el día que cambia la hora no dura 24.
    match (hoy.difference(&aquel).as_seconds() as f64 / 86400.0).round() as i64 {
        i64::MIN..=0 => t_con("hoy, {hora}", &[("hora", &a_la_hora(&fecha))]),
        1 => t("ayer"),
        dias @ 2..31 => t_con("hace {dias} días", &[("dias", &dias)]),
        _ => fecha.format("%-d %b %Y").map(Into::into).unwrap_or_default(),
    }
}

pub fn a_la_hora(fecha: &glib::DateTime) -> String {
    fecha.format("%H:%M").map(Into::into).unwrap_or_default()
}

/// «20 s», «4 min», «2 h»: cuánto hace de un momento que viene en segundos de reloj.
pub fn hace(momento: f64) -> String {
    let segundos = (glib::real_time() as f64 / 1e6 - momento).max(1.0) as u64;
    match segundos {
        0..60 => format!("{segundos} s"),
        60..3600 => format!("{} min", segundos / 60),
        _ => format!("{} h", segundos / 3600),
    }
}

#[cfg(test)]
mod pruebas {
    use super::*;

    #[test]
    fn se_cuentan_dias_de_calendario_y_no_de_24_horas() {
        let hace_dias =
            |dias: i32| glib::DateTime::now_local().unwrap().add_days(-dias).unwrap().to_utc().unwrap().format_iso8601().unwrap();
        assert!(cuando(&hace_dias(0)).starts_with("hoy, "));
        assert_eq!((cuando(&hace_dias(1)), cuando(&hace_dias(6))), ("ayer".into(), "hace 6 días".into()));
        assert_eq!(cuando("no es una fecha"), "");
    }
}
