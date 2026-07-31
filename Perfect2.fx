// SM2_ExtendedMultiColorIsolator.fx
// Multi-parameter HSL isolator with discrete Shadow, Midtone, and Highlight target colors.

#include "ReShade.fxh"

// ==========================================
// SELECTION PARAMETERS (Sourcing unchanged)
// ==========================================
uniform float TargetHue <
    ui_type = "slider";
    ui_label = "Armor Color Hue (Source)";
    ui_desc = "Adjust to target your purple armor perfectly. (0.80 to 0.90)";
    ui_min = 0.0; ui_max = 1.0;
> = 0.85;

uniform float HueTolerance <
    ui_type = "slider";
    ui_label = "Hue Window Size (Range)";
    ui_desc = "Turn this up until your whole armor plate set turns green.";
    ui_min = 0.01; ui_max = 0.50;
> = 0.22;

uniform float MinSaturation <
    ui_type = "slider";
    ui_label = "UI Filter (Min Saturation)";
    ui_desc = "Keeps colorless elements and white UI text clean.";
    ui_min = 0.00; ui_max = 0.20;
> = 0.08;

// ==========================================
// EXTENDED OUTPUT PARAMETERS (The Color Wheel)
// ==========================================
uniform float3 ShadowColor <
    ui_type = "color";
    ui_label = "1. Armor Shadow Color";
    ui_desc = "Applied to the dark crevices, recess shading, and unlit armor plates.";
> = float3(0.0, 0.25, 0.05); // Deep Forest Green

uniform float3 MidtoneColor <
    ui_type = "color";
    ui_label = "2. Armor Midtone Color";
    ui_desc = "The primary body color seen on flat plates under standard lighting.";
> = float3(0.0, 1.0, 0.0); // Vibrant Neon Green

uniform float3 HighlightColor <
    ui_type = "color";
    ui_label = "3. Armor Highlight Color";
    ui_desc = "Applied to the sunlit surfaces, shoulder ridges, and glossy glints.";
> = float3(0.0, 0.9, 1.0); // Electric Cyan/Blue Shift

uniform float GradientSharpness <
    ui_type = "slider";
    ui_label = "Gradient Shift Sharpness";
    ui_desc = "Controls how rapidly the shadows blend into midtones and highlights.";
    ui_min = 0.5; ui_max = 3.0;
> = 1.2;

uniform float BrightnessBoost <
    ui_type = "slider";
    ui_label = "Output Brightness Intensity";
    ui_min = 1.0; ui_max = 2.5;
> = 1.5;


// RGB to HSL Converter
float3 RGBtoHSL(float3 color)
{
    float maxVal = max(color.r, max(color.g, color.b));
    float minVal = min(color.r, min(color.g, color.b));
    float h = 0.0, s = 0.0, l = (maxVal + minVal) / 2.0;

    if (maxVal != minVal)
    {
        float d = maxVal - minVal;
        s = l > 0.5 ? d / (2.0 - maxVal - minVal) : d / (maxVal + minVal);
        
        if (maxVal == color.r)
            h = (color.g - color.b) / d + (color.g < color.b ? 6.0 : 0.0);
        else if (maxVal == color.g)
            h = (color.b - color.r) / d + 2.0;
        else if (maxVal == color.b)
            h = (color.r - color.g) / d + 4.0;
            
        h /= 6.0;
    }
    return float3(h, s, l);
}

// Main processing pass
float3 ProcessExtendedMultiColor(float4 vpos : SV_Position, float2 texcoord : TEXCOORD) : SV_Target
{
    float3 origColor = tex2D(ReShade::BackBuffer, texcoord).rgb;
    float3 hsl = RGBtoHSL(origColor);
    
    // 1. Check Hue alignment with original purple armor profile
    float hueDiff = abs(hsl.x - TargetHue);
    if (hueDiff > 0.5) hueDiff = 1.0 - hueDiff; 
    
    // 2. Protect white UI text from shifting
    if (hsl.y < MinSaturation || hsl.z > 0.96) return origColor;
    
    // 3. If pixel matches the armor profile, calculate the extended color wheel mix
    if (hueDiff < HueTolerance)
    {
        float weight = 1.0 - (hueDiff / HueTolerance);
        weight = smoothstep(0.0, 1.0, weight);
        
        // Normalize the armor lightness curve (0.0 shadow to 1.0 highlight)
        float lightCurve = pow(hsl.z, GradientSharpness);
        float3 extendedOutputColor = float3(0.0, 0.0, 0.0);
        
        // Multi-point color wheel distribution based on lighting depth
        if (lightCurve < 0.5)
        {
            // Smoothly transition between Shadow Color and Midtone Color
            extendedOutputColor = lerp(ShadowColor, MidtoneColor, lightCurve * 2.0);
        }
        else
        {
            // Smoothly transition between Midtone Color and Highlight Color
            extendedOutputColor = lerp(MidtoneColor, HighlightColor, (lightCurve - 0.5) * 2.0);
        }
        
        // Re-inject the game engine's light depth and scale brightness
        float3 finalArmorColor = extendedOutputColor * hsl.z * BrightnessBoost;
        
        return lerp(origColor, finalArmorColor, weight);
    }
    
    return origColor;
}

technique SM2_ExtendedMultiColorIsolator
{
    pass
    {
        VertexShader = PostProcessVS;
        PixelShader = ProcessExtendedMultiColor;
    }
}
