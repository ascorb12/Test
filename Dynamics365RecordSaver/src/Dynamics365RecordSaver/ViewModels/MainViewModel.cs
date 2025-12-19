using CommunityToolkit.Mvvm.ComponentModel;

namespace Dynamics365RecordSaver.ViewModels;

public partial class MainViewModel : ObservableObject
{
    [ObservableProperty]
    private ObservableObject? _currentView;

    private readonly ConfigurationViewModel _configurationViewModel;

    public MainViewModel(ConfigurationViewModel configurationViewModel)
    {
        _configurationViewModel = configurationViewModel;

        // Start with configuration view
        CurrentView = _configurationViewModel;
    }
}
