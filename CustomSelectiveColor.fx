/*
    Custom Color Swap Shader for ReShade
    Allows picking a source color and replacing it with a target color via color wheels.
*/

#include "ReShade.fxh"

uniform float3 uSourceColor <
    ui_type = "color";
    ui_label = "Source Color (Armor Color)";
    ui_tooltip = "Pick the color you want to replace (e.g., Volupus Pink).";
> = float3(0.5, 0.0, 0.2); 

uniform float3 uTargetColor <
    ui_type = "color";
    ui_label = "Target Color (New Custom Color)";
    ui_tooltip = "Pick the new color you want your armor to become.";
> = float3(0.0, 1.0, 0.0); 

uniform float uTolerance <
    ui_type = "slider";
    ui_label = "Tolerance";
    ui_tooltip = "How closely the pixel color must match the source color.";
    ui_min = 0.0;
    ui_max = 1.0;
    ui_step = 0.01;
> = 0.15;

uniform float uFuzziness <
    ui_type = "slider";
    ui_label = "Fuzziness / Softness";
    ui_tooltip = "Smooths the edges of the color replacement to prevent jagged lines.";
    ui_min = 0.0;
    ui_max = 0.5;
    ui_step = 0.01;
> = 0.05;

float4 ColorSwapPass(float4 vpos : SV_Position, float2 texcoord : TEXCOORD) : SV_Target
{
    float4 color = tex2D(ReShade::BackBuffer, texcoord);
    
    float dist = distance(color.rgb, uSourceColor);
    float mask = smoothstep(uTolerance + uFuzziness, uTolerance, dist);
    
    float originalLuma = dot(color.rgb, float3(0.299, 0.587, 0.114));
    float targetLuma = dot(uTargetColor, float3(0.299, 0.587, 0.114));
    
    float3 shadedTarget = uTargetColor * (originalLuma / max(targetLuma, 0.001));
    shadedTarget = clamp(shadedTarget, 0.0, 1.0);
    
    color.rgb = lerp(color.rgb, shadedTarget, mask);
    return color;
}

technique CustomColorSwap
{
    pass
    {
        VertexShader = PostProcessVS;
        PixelShader = ColorSwapPass;
    }
}
