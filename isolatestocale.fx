/*-----------------------------------------------------------------------------------------------------
    ColorSignalIsolator.fx
    A ReShade shader designed to segment colors functionally (Warm, Cool, Neutral) 
    and apply separate scales to maximize tactical/visual signal separation.
-----------------------------------------------------------------------------------------------------*/

#include "ReShade.fxh"

// --- UI SLIDERS & PRESETS ---

uniform int UI_Preset <
    ui_type = "combo";
    ui_label = "Color Profile Preset";
    ui_tooltip = "Choose a default profile configuration.";
    ui_items = "Custom\0Grimdark Tactical\0High Contrast Signal\0Vibrant Isolation\0";
> = 0;

// Warm Group Controls
uniform float Warm_Threshold <
    ui_type = "slider";
    ui_label = "Warm Hue Window";
    ui_tooltip = "Defines how far into the red/yellow spectrum counts as a warm signal.";
    ui_min = 0.0; ui_max = 1.0; ui_step = 0.01;
> = 0.15;

uniform float Warm_Saturation <
    ui_type = "slider";
    ui_label = "Warm Saturation Scale";
    ui_min = 0.0; ui_max = 3.0; ui_step = 0.05;
> = 1.30;

uniform float Warm_Contrast <
    ui_type = "slider";
    ui_label = "Warm Contrast Scale";
    ui_min = 0.5; ui_max = 2.0; ui_step = 0.05;
> = 1.15;

// Cool Group Controls
uniform float Cool_Threshold <
    ui_type = "slider";
    ui_label = "Cool Hue Window";
    ui_tooltip = "Defines the width of the blue/green spectrum window.";
    ui_min = 0.4; ui_max = 0.8; ui_step = 0.01;
> = 0.55;

uniform float Cool_Saturation <
    ui_type = "slider";
    ui_label = "Cool Saturation Scale";
    ui_min = 0.0; ui_max = 3.0; ui_step = 0.05;
> = 0.85;

uniform float Cool_Contrast <
    ui_type = "slider";
    ui_label = "Cool Contrast Scale";
    ui_min = 0.5; ui_max = 2.0; ui_step = 0.05;
> = 0.95;

// Neutral / Background Controls
uniform float Neutral_Saturation <
    ui_type = "slider";
    ui_label = "Neutral Saturation Scale";
    ui_tooltip = "De-saturate backgrounds/metals to let structural colors pop.";
    ui_min = 0.0; ui_max = 1.0; ui_step = 0.05;
> = 0.40;

uniform float Neutral_Contrast <
    ui_type = "slider";
    ui_label = "Neutral Contrast Scale";
    ui_min = 0.5; ui_max = 2.0; ui_step = 0.05;
> = 1.00;

// Global Debug Mode
uniform bool Show_Isolations <
    ui_type = "toggle";
    ui_label = "Debug: Show Groups";
    ui_tooltip = "Red = Warm Group, Blue = Cool Group, Gray = Neutral Group.";
> = false;


// --- MATHEMATICAL FUNCTIONS ---

// Converts RGB to HSV spectrum for functional segmentation
float3 RGBtoHSV(float3 c) {
    float4 K = float4(0.0, -1.0 / 3.0, 2.0 / 3.0, -1.0);
    float4 p = lerp(float4(c.bg, K.wz), float4(c.gb, K.xy), step(c.b, c.g));
    float4 q = lerp(float4(p.xyw, c.r), float4(c.r, p.yzx), step(p.x, c.r));

    float d = q.x - min(q.w, q.y);
    float e = 1.0e-10;
    return float3(abs(q.z + (q.w - q.y) / (6.0 * d + e)), d / (q.x + e), q.x);
}

// Converts HSV back to RGB
float3 HSVtoRGB(float3 c) {
    float4 K = float4(1.0, 2.0 / 3.0, 1.0 / 3.0, 3.0);
    float3 p = abs(frac(c.xxx + K.xyz) * 6.0 - K.www);
    return c.z * lerp(K.xxx, clamp(p - K.xxx, 0.0, 1.0), c.y);
}

// Applies adjustable contrast curves around a mid-gray point
float3 ApplyContrast(float3 color, float contrast) {
    return clamp((color - 0.5) * contrast + 0.5, 0.0, 1.0);
}


// --- MAIN PIXEL SHADER ---

float4 PS_ColorSignalIsolator(float4 vpos : SV_Position, float2 texcoord : TEXCOORD) : SV_Target {
    float4 baseColor = tex2D(ReShade::BackBuffer, texcoord);
    float3 rgb = baseColor.rgb;
    float3 hsv = RGBtoHSV(rgb);

    // Dynamic preset overrides if selected
    float w_sat = Warm_Saturation; float w_con = Warm_Contrast;
    float c_sat = Cool_Saturation; float c_con = Cool_Contrast;
    float n_sat = Neutral_Saturation; float n_con = Neutral_Contrast;

    // Preset 1: Grimdark Tactical (Muted backgrounds, striking warm hazards/plasma)
    if (UI_Preset == 1) {
        w_sat = 1.50; w_con = 1.20;
        c_sat = 0.50; c_con = 0.85;
        n_sat = 0.15; n_con = 1.10;
    }
    // Preset 2: High Contrast Signal (Maximum information split, clean differentiation)
    else if (UI_Preset == 2) {
        w_sat = 1.80; w_con = 1.30;
        c_sat = 1.40; c_con = 1.30;
        n_sat = 0.00; n_con = 0.90;
    }
    // Preset 3: Vibrant Isolation (Hyper-rich color groups)
    else if (UI_Preset == 3) {
        w_sat = 2.00; w_con = 1.00;
        c_sat = 2.00; c_con = 1.00;
        n_sat = 0.70; n_con = 1.00;
    }

    // Isolate color signals into separate categories based on Hue & Saturation
    bool isWarm = (hsv.x <= Warm_Threshold || hsv.x >= (1.0 - Warm_Threshold)) && (hsv.y > 0.15);
    bool isCool = (abs(hsv.x - Cool_Threshold) <= 0.18) && (hsv.y > 0.15);

    float3 processedRgb;

    if (Show_Isolations) {
        // Visual debugging mask
        if (isWarm) processedRgb = float3(1.0, 0.1, 0.1);
        else if (isCool) processedRgb = float3(0.1, 0.4, 1.0);
        else processedRgb = float3(hsv.z, hsv.z, hsv.z); // Grayscale values for neutral
    } 
    else {
        // Apply mathematical transformations per specific isolated group
        if (isWarm) {
            hsv.y = clamp(hsv.y * w_sat, 0.0, 1.0);
            processedRgb = HSVtoRGB(hsv);
            processedRgb = ApplyContrast(processedRgb, w_con);
        }
        else if (isCool) {
            hsv.y = clamp(hsv.y * c_sat, 0.0, 1.0);
            processedRgb = HSVtoRGB(hsv);
            processedRgb = ApplyContrast(processedRgb, c_con);
        }
        else { // Neutral backgrounds, terrain, metallic structures
            hsv.y = clamp(hsv.y * n_sat, 0.0, 1.0);
            processedRgb = HSVtoRGB(hsv);
            processedRgb = ApplyContrast(processedRgb, n_con);
        }
    }

    return float4(processedRgb, baseColor.a);
}


// --- TECHNIQUES ---

technique ColorSignalIsolator {
    pass {
        VertexShader = PostProcessVS;
        PixelShader = PS_ColorSignalIsolator;
    }
}
