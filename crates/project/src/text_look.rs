//! The look of a graphics template's title (font, size, colours, stroke, background, shadow), to put on other titles.

use filmcraft_time::Tick;

use crate::effect::{EffectInstance, ParamDef, ParamKind, find_effect};
use crate::graphic::{TEXT_LAYER, text_chars};
use crate::graphic_design::{CharStyle, range_styles};
use crate::gtemplate::GraphicsTemplate;
use crate::keyframe::{Param, ParamValue};

/// Text properties that say where the words go rather than how they look: a title keeps its own.
const LAYOUT: [&str; 4] = ["align", "box_width", "box_height", "vertical"];
/// Properties in pixels of the layer: they follow its scale and the frame size.
const LENGTHS: [&str; 10] = [
    "size",
    "leading",
    "baseline_shift",
    "stroke_width",
    "stroke2_width",
    "background_size",
    "background_radius",
    "shadow_distance",
    "shadow_size",
    "shadow_blur",
];

/// Font, size and appearance values, with lengths in pixels of the frame they were read for.
pub struct TextLook(Vec<(&'static ParamDef, ParamValue)>);

impl TextLook {
    /// The look of the template's title on a `canvas`-sized frame; `None` when the template shows no text.
    pub fn of_template(template: &GraphicsTemplate, canvas: (u32, u32)) -> Option<Self> {
        // the middle of the clip: after an intro animation, before an outro
        let at = Tick(template.duration.0 / 2);
        let (layers, _) = template.instantiate(canvas);
        layers.iter().filter(|layer| layer.enabled && is_text(layer)).map(|layer| Self::of_layer(layer, at)).reduce(Self::larger)
    }

    fn of_layer(layer: &EffectInstance, at: Tick) -> Self {
        let mut look = Self(look_params().map(|def| (def, value_at(layer, def, at))).collect());
        look.take_char_style(&style_of_all_characters(layer, at));
        look.scale_lengths(full_scale(layer));
        look
    }

    /// The first of two equally large titles.
    fn larger(self, other: Self) -> Self {
        if other.size() > self.size() { other } else { self }
    }

    fn size(&self) -> f64 {
        self.0.iter().find(|(def, _)| def.id == "size").and_then(|(_, value)| value.as_f64()).unwrap_or(0.0)
    }

    /// Gives `layer` this look, as large in the frame as the template's own title. Its words, place, scale and
    /// keyframes of other properties stay; its characters lose the styles of their own.
    pub fn put_on(&self, layer: &mut EffectInstance) {
        let mut look = Self(self.0.clone());
        look.scale_lengths(1.0 / full_scale(layer));
        for (def, value) in look.0 {
            layer.params.insert(def.id.to_string(), Param::new(in_range(def, value)));
        }
        if let Some(extra) = layer.layer.as_mut() {
            extra.runs.clear();
        }
    }

    fn scale_lengths(&mut self, by: f64) {
        for (def, value) in &mut self.0 {
            if let ParamValue::Float(length) = value
                && LENGTHS.contains(&def.id)
            {
                *length *= by;
            }
        }
    }

    fn take_char_style(&mut self, style: &CharStyle) {
        let text = |v: &Option<String>| v.clone().map(ParamValue::Text);
        let float = |v: Option<f32>| v.map(|v| ParamValue::Float(v.into()));
        let bool = |v: Option<bool>| v.map(ParamValue::Bool);
        let choice = |v: Option<u32>| v.map(ParamValue::Choice);
        let color = |v: Option<[f32; 4]>| v.map(ParamValue::Color);
        let overrides = [
            ("font", text(&style.font)),
            ("font_style", text(&style.font_style)),
            ("size", float(style.size)),
            ("fill_color", color(style.fill)),
            // a character's own colour is never a gradient
            ("fill_kind", choice(style.fill.map(|_| 0))),
            ("stroke", bool(style.stroke)),
            ("stroke_color", color(style.stroke_color)),
            ("stroke_width", float(style.stroke_width)),
            ("stroke_type", choice(style.stroke_type)),
            ("stroke2", bool(style.stroke2)),
            ("stroke2_color", color(style.stroke2_color)),
            ("stroke2_width", float(style.stroke2_width)),
            ("stroke2_type", choice(style.stroke2_type)),
            ("faux_bold", bool(style.faux_bold)),
            ("faux_italic", bool(style.faux_italic)),
            ("underline", bool(style.underline)),
            ("strikethrough", bool(style.strikethrough)),
            ("tracking", float(style.tracking)),
            ("baseline_shift", float(style.baseline_shift)),
            ("caps", choice(style.caps)),
        ];
        for (id, value) in overrides {
            if let (Some(value), Some(entry)) = (value, self.0.iter_mut().find(|(def, _)| def.id == id)) {
                entry.1 = value;
            }
        }
    }
}

/// Whether a layer is a text layer.
pub fn is_text(layer: &EffectInstance) -> bool {
    layer.effect == TEXT_LAYER
}

fn look_params() -> impl Iterator<Item = &'static ParamDef> {
    let params = find_effect(TEXT_LAYER).map_or(&[][..], |def| &def.params);
    params.iter().filter(|def| matches!(def.group, Some("Text" | "Appearance")) && !LAYOUT.contains(&def.id))
}

fn value_at(layer: &EffectInstance, def: &ParamDef, at: Tick) -> ParamValue {
    layer.param(def.id).map_or_else(|| def.default.clone(), |param| param.value_at(at))
}

/// The style every character has; empty when parts of the text are styled differently.
fn style_of_all_characters(layer: &EffectInstance, at: Tick) -> CharStyle {
    let count = text_chars(layer, at);
    let runs = layer.layer.as_ref().map_or(&[][..], |extra| &extra.runs);
    let mut styles = range_styles(runs, count, 0, count).into_iter();
    let first = styles.next().unwrap_or_default();
    if styles.all(|style| style == first) { first } else { CharStyle::default() }
}

/// The layer's scale as a factor; for an animated one the largest, so a title that pops in counts as fully grown.
fn full_scale(layer: &EffectInstance) -> f64 {
    let Some(scale) = layer.param("scale") else { return 1.0 };
    let largest = if scale.is_animated() {
        scale.keyframes.iter().filter_map(|key| key.value.as_f64()).fold(0.0, f64::max)
    } else {
        scale.value.as_f64().unwrap_or(100.0)
    };
    if largest.is_finite() && largest > 0.0 { largest / 100.0 } else { 1.0 }
}

fn in_range(def: &ParamDef, value: ParamValue) -> ParamValue {
    match (&def.kind, value) {
        (ParamKind::Float { min, max, .. }, ParamValue::Float(value)) => ParamValue::Float(value.clamp(*min, *max)),
        (_, value) => value,
    }
}
