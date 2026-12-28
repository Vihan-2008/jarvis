# The small window that says JARVIS is being updated (Windows; a Mac has update_sign.js). jcc/update_helper.py starts it
# from a copy outside JARVIS's folder. It closes by itself when its file is gone, or when the updater has ended.
param([string]$File, [int]$Updater, [string]$Version, [switch]$Light, [string]$Picture = '')
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName PresentationFramework, PresentationCore, WindowsBase
$look = if ($Light) { @{ ground = '#FFFFFF'; ink = '#161617'; soft = '#535354'; edge = '#22161617'; track = '#14161617'; line = '#1F5FCF' } }
        else { @{ ground = '#101014'; ink = '#F3F3F2'; soft = '#B4B4B3'; edge = '#26F3F3F2'; track = '#1FF3F3F2'; line = '#7FB2FF' } }
[xml]$page = @"
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="JARVIS" Width="464" Height="172" WindowStyle="None" AllowsTransparency="True" Background="Transparent" Opacity="0"
        ResizeMode="NoResize" WindowStartupLocation="CenterScreen" Topmost="True" ShowInTaskbar="False" FontFamily="Segoe UI Variable Text, Segoe UI" UseLayoutRounding="True">
  <Border Margin="24" CornerRadius="16" Background="$($look.ground)" BorderBrush="$($look.edge)" BorderThickness="1">
    <Border.Effect><DropShadowEffect BlurRadius="24" ShadowDepth="6" Direction="270" Opacity="0.35"/></Border.Effect>
    <Grid Margin="22,20,16,20">
      <Grid.RowDefinitions><RowDefinition Height="Auto"/><RowDefinition Height="*"/><RowDefinition Height="Auto"/></Grid.RowDefinitions>
      <Grid.ColumnDefinitions><ColumnDefinition Width="Auto"/><ColumnDefinition Width="*"/><ColumnDefinition Width="Auto"/></Grid.ColumnDefinitions>
      <Image x:Name="Logo" Width="40" Height="40" Margin="0,0,14,0" VerticalAlignment="Center" Visibility="Collapsed" RenderOptions.BitmapScalingMode="HighQuality"/>
      <StackPanel Grid.Column="1" VerticalAlignment="Center">
        <TextBlock x:Name="Head" FontSize="16" FontWeight="SemiBold" Foreground="$($look.ink)" TextWrapping="Wrap"/>
        <TextBlock x:Name="Body" FontSize="13" Margin="0,3,0,0" Foreground="$($look.soft)" TextWrapping="Wrap"/>
      </StackPanel>
      <Button x:Name="Hide" Grid.Column="2" Width="30" Height="30" VerticalAlignment="Top" Margin="8,-8,-4,0" ToolTip="Hide" AutomationProperties.Name="Hide">
        <Button.Template><ControlTemplate TargetType="Button">
          <Border x:Name="Back" CornerRadius="8" Background="Transparent">
            <Path Data="M0,0 L9,9 M9,0 L0,9" Stroke="$($look.soft)" StrokeThickness="1.4" StrokeStartLineCap="Round" StrokeEndLineCap="Round" HorizontalAlignment="Center" VerticalAlignment="Center"/>
          </Border>
          <ControlTemplate.Triggers>
            <Trigger Property="IsMouseOver" Value="True"><Setter TargetName="Back" Property="Background" Value="$($look.track)"/></Trigger>
            <Trigger Property="IsKeyboardFocused" Value="True"><Setter TargetName="Back" Property="Background" Value="$($look.track)"/></Trigger>
          </ControlTemplate.Triggers>
        </ControlTemplate></Button.Template>
      </Button>
      <Border x:Name="Bar" Grid.Row="2" Grid.ColumnSpan="3" Height="3" CornerRadius="1.5" Margin="0,0,6,0" Background="$($look.track)" ClipToBounds="True">
        <Canvas x:Name="Track"><Border x:Name="Line" Width="110" Height="3" CornerRadius="1.5" Background="$($look.line)" Canvas.Left="-110"/></Canvas>
      </Border>
    </Grid>
  </Border>
</Window>
"@
$window = [Windows.Markup.XamlReader]::Load((New-Object System.Xml.XmlNodeReader $page))
$window.FindName('Head').Text = "Updating JARVIS to $Version"
$window.FindName('Body').Text = "It opens by itself in about a minute."
if ($Picture -and (Test-Path -LiteralPath $Picture)) {
    try {
        $image = New-Object Windows.Media.Imaging.BitmapImage
        $image.BeginInit(); $image.CacheOption = 'OnLoad'; $image.UriSource = [Uri]$Picture; $image.EndInit()      # (OnLoad: the file is not kept open)
        $window.FindName('Logo').Source = $image; $window.FindName('Logo').Visibility = 'Visible'
    } catch { }
}
$moves = [Windows.SystemParameters]::ClientAreaAnimation
$script:leaving = $false
function Leave {
    if ($script:leaving) { return }
    $script:leaving = $true
    if (-not $moves) { $window.Close(); return }
    $away = New-Object Windows.Media.Animation.DoubleAnimation 0, ([TimeSpan]::FromMilliseconds(180))
    $away.Add_Completed({ $window.Close() })
    $window.BeginAnimation([Windows.Window]::OpacityProperty, $away)
}
# JARVIS is back: when this window is the one in use, JARVIS's own takes its place in front. (Windows opens a program that
# another one started behind what is in use. An owner who went on to something else is left alone.)
function HandOver {
    if (-not $window.IsActive) { return }
    try {
        $back = Get-Process -Name JARVIS -ErrorAction Stop | Where-Object { $_.MainWindowHandle -ne 0 } | Sort-Object StartTime | Select-Object -Last 1
        if ($back) { Add-Type -AssemblyName Microsoft.VisualBasic; [Microsoft.VisualBasic.Interaction]::AppActivate($back.Id) }
    } catch { }
}
$window.FindName('Hide').Add_Click({ Leave })
$window.Add_KeyDown({ param($from, $key) if ($key.Key -eq 'Escape') { Leave } })
$window.Add_MouseLeftButtonDown({ try { $window.DragMove() } catch { } })
$window.Add_ContentRendered({
    if ($moves) {
        $window.BeginAnimation([Windows.Window]::OpacityProperty, (New-Object Windows.Media.Animation.DoubleAnimation 1, ([TimeSpan]::FromMilliseconds(200))))
        $run = New-Object Windows.Media.Animation.DoubleAnimation -110, $window.FindName('Track').ActualWidth, ([TimeSpan]::FromMilliseconds(1700))
        $run.EasingFunction = New-Object Windows.Media.Animation.SineEase -Property @{ EasingMode = 'EaseInOut' }
        $run.RepeatBehavior = [Windows.Media.Animation.RepeatBehavior]::Forever
        $window.FindName('Line').BeginAnimation([Windows.Controls.Canvas]::LeftProperty, $run)
    } else { $window.Opacity = 1; $window.FindName('Bar').Visibility = 'Hidden' }           # (a line that stands still would look like progress that is stuck)
    [void]$window.Activate()
    if (Test-Path -LiteralPath $File) { try { [IO.File]::WriteAllText($File, 'shown') } catch { } }
})
$timer = New-Object Windows.Threading.DispatcherTimer
$timer.Interval = [TimeSpan]::FromMilliseconds(250)
$timer.Add_Tick({ if (-not (Test-Path -LiteralPath $File) -or -not (Get-Process -Id $Updater -ErrorAction SilentlyContinue)) { $timer.Stop(); HandOver; Leave } })
$timer.Start()
[void]$window.ShowDialog()
