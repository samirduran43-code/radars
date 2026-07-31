// SM2_PerfectArmorIsolator.fx
// High-precision HSL-based color isolation for Space Marine 2 armor swaps.

#include "ReShade.fxh"

uniform float3 TargetColor <
    ui_type = "color";
    ui_label = "Target Color (New Armor Color)";
> = float3(0.0, 1.0, 0.0); // Neon Green

uniform float TargetHue <
    ui_type = "slider";
    ui_label = "Armor Color Hue";
    ui_desc = "Adjust this to target your purple armor perfectly. 0.80 to 0.90 is purple.";
    ui_min = 0.0; ui_max = 1.0;
> = 0.85;

uniform float HueTolerance <
    ui_type = "slider";
    ui_label = "Hue Window Size (Range)";
    ui_desc = "Turn this up until your whole armor plate set turns green.";
    ui_min = 0.01; ui_max = 0.50;
> = 0.15;

uniform float MinSaturation <
    ui_type = "slider";
    ui_label = "UI Filter (Min Saturation)";
    ui_desc = "UI text has 0 saturation. This keeps white text clean.";
    ui_min = 0.00; ui_max = 0.20;
> = 0.08;

// Helper to convert RGB to HSL color space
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

float3 ProcessHSLSwap(float4 vpos : SV_Position, float2 texcoord : TEXCOORD) : SV_Target
{
    float3 origColor = tex2D(ReShade::BackBuffer, texcoord).rgb;
    float3 hsl = RGBtoHSL(origColor);
    
    // 1. Calculate how close the pixel's hue is to our target purple hue
    float hueDiff = abs(hsl.x - TargetHue);
    if (hueDiff > 0.5) hueDiff = 1.0 - hueDiff; // Wrap around color wheel
    
    // 2. Absolute protection for white UI text and colorless environment fog
    if (hsl.y < MinSaturation || hsl.z > 0.96) return origColor;
    
    // SWAP CONDITION: Check if the pixel falls inside our Hue window
    if (hueDiff < HueTolerance)
    {
        // Smoothly blend edges
        float weight = 1.0 - (hueDiff / HueTolerance);
        weight = smoothstep(0.0, 1.0, weight);
        
        // Retain original illumination map data to preserve surface depth
        float3 swapped = TargetColor * hsl.z * 1.5;
        return lerp(origColor, swapped, weight);
    }
    
    return origColor;
}

technique SM2_PerfectArmorIsolator
{
    pass
    {
        VertexShader = PostProcessVS;
        PixelShader = ProcessHSLSwap;
    }
}
