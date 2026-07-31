// ScreamerPinkIsolator.fx
// Custom ReShade shader targeting Screamer Pink armor while isolating UI and environment background.

#include "ReShade.fxh"

uniform float3 TargetColor <
    ui_type = "color";
    ui_label = "Target Color (New Armor Color)";
> = float3(0.0, 1.0, 0.0); // Neon Green

uniform float SelectionSharpness <
    ui_type = "slider";
    ui_label = "Color Targeting Sharpness";
    ui_desc = "Higher values tighten the selection to just the armor plates.";
    ui_min = 1.0; ui_max = 20.0;
> = 8.0;

uniform float BrightnessThreshold <
    ui_type = "slider";
    ui_label = "UI Text Prevention";
    ui_desc = "Prevents pure white UI text from shifting colors.";
    ui_min = 0.80; ui_max = 0.99;
> = 0.95;

float3 ProcessScreamerSwap(float4 vpos : SV_Position, float2 texcoord : TEXCOORD) : SV_Target
{
    float3 origColor = tex2D(ReShade::BackBuffer, texcoord).rgb;
    
    // 1. Calculate color ratios to isolate Screamer Pink's unique magenta footprint
    // Screamer Pink in engine lighting typically renders with a strong Red component and a moderate Blue component, while Green is very low.
    float rRatio = origColor.r / (origColor.g + 0.001);
    float bRatio = origColor.b / (origColor.g + 0.001);
    
    // Target signature: High red-to-green ratio combined with a healthy blue-to-green accent
    float mask = (rRatio > 1.8 && bRatio > 0.8) ? 1.0 : 0.0;
    
    // 2. Smooth out the armor detection threshold using a power curve to avoid jaggy edges
    float colorDistance = distance(origColor, float3(0.48, 0.08, 0.27)); // Average in-game Screamer Pink values
    float smoothMask = pow(max(1.0 - (colorDistance * 2.0), 0.0), SelectionSharpness);
    
    // Combine structural mask and proximity curves
    float finalMask = mask * smoothMask;
    
    // 3. Absolute safety cutoff for UI elements
    float luma = dot(origColor, float3(0.299, 0.587, 0.114));
    float maxChannel = max(origColor.r, max(origColor.g, origColor.b));
    if (maxChannel > BrightnessThreshold && origColor.g > 0.8)
    {
        finalMask = 0.0; // Instantly kills the swap on flat white UI text and glowing icons
    }
    
    // Apply swap exclusively to matching pixels
    if (finalMask > 0.01)
    {
        return lerp(origColor, TargetColor * luma * 1.5, finalMask);
    }
    
    return origColor;
}

technique ScreamerPinkIsolator
{
    pass
    {
        VertexShader = PostProcessVS;
        PixelShader = ProcessScreamerSwap;
    }
}
